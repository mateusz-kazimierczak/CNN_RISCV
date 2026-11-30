"""Rebuild the paper's numeric tables from the retained Spike, RTL and DC results."""
import csv
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESULTS = HERE.parents[1] / "results"
STAGES = [
    ("B0", "A0", "baseline", "baseline"),
    ("B1", "B1.7", "baseline", "baseline"),
    ("X1", "X1", "full-custom", "x1"),
    ("X2", "X2", "full-custom", "x2"),
    ("X3", "X3", "full-postinc", "x3"),
    ("X4", "X4", "full-dwmac", "x4"),
    ("X5", "X5", "full-x5", "x4"),
]


def summary(folder):
    return json.loads((RESULTS / folder / "summary.json").read_text())


def collect():
    with (RESULTS / "midterm/progression.csv").open() as stream:
        profiles = {r["stage"]: r for r in csv.DictReader(stream)}
    measurements = []
    for stage, profile_id, run, hardware in STAGES:
        profile = profiles[profile_id]
        rtl = summary(f"cvw/{run}")["runs"][stage]
        cad = summary(f"synthesis/{hardware}")
        assert rtl["status"] == "PASS" and int(rtl["output_bytes_compared"]) == 1000
        assert cad["accepted_measurement"] and cad["final_checkpoint_reload_verified"]
        assert cad["design_rule_clean"] and cad["clock_target_ns"] == 25
        assert rtl["integration"]["config_sha256"] == cad["configuration_sha256"]
        cycles, inst = int(rtl["cycles"]), int(rtl["instructions"])
        assert inst == int(profile["instructions"])
        assert sum(map(int, rtl.get("custom_instructions", {}).values())) == int(profile["custom_encoding_instructions"])
        path = cad["critical_path"]
        row = dict(stage=stage, mapped_core="B0" if hardware == "baseline" else hardware.upper(),
                   retired_instructions=inst, rtl_cycles=cycles, cpi=cycles/inst,
                   cell_area_library_units=cad["area"], arrival_ns=path["arrival_ns"],
                   setup_slack_ns=path["slack_ns"], target_period_ns=cad["clock_target_ns"],
                   standard_cells=cad["standard_cell_count"], sequential_cells=cad["sequential_cell_count"])
        for field in ("load", "store", "integer_alu", "multiply", "divide_remainder",
                      "conditional_branch", "jump", "other", "custom", "memory_instructions",
                      "custom_encoding_instructions", "executable_code_bytes"):
            row[field] = int(profile[field])
        row.update(mac_per_instruction=385187552/inst, memory_instructions_per_mac=row["memory_instructions"]/385187552,
                   custom_percent=100*row["custom_encoding_instructions"]/inst,
                   rtl_evidence=f"results/cvw/{run}/summary.json", dc_evidence=f"results/synthesis/{hardware}/summary.json",
                   spike_stage=profile_id, elf_sha256=rtl["elf_sha256"], core_sha256=cad["configuration_sha256"])
        measurements.append(row)
    b0, b1 = measurements[:2]
    previous = b0
    for r in measurements:
        area_ratio = r["cell_area_library_units"]/b0["cell_area_library_units"]
        r.update(area_over_b0_pct=100*(area_ratio-1), step_cycle_speedup=previous["rtl_cycles"]/r["rtl_cycles"],
                 speedup_vs_b0=b0["rtl_cycles"]/r["rtl_cycles"], speedup_vs_b1=b1["rtl_cycles"]/r["rtl_cycles"])
        r["instruction_reduction_vs_b0_pct"] = 100*(1-r["retired_instructions"]/b0["retired_instructions"])
        r["speedup_per_area_vs_b1"] = r["speedup_vs_b1"]/area_ratio
        previous = r
    return measurements


def tex_rows(name, rows):
    body = "\n".join(" & ".join(row) + r" \\" for row in rows)
    return "\\newcommand{\\" + name + "}{%\n" + body + "\n}\n"


def main():
    rows = collect()
    tex = tex_rows("modelrows", [[r["stage"], f'{r["retired_instructions"]:,}', f'{r["rtl_cycles"]:,}',
                                  f'{r["cpi"]:.3f}', f'{r["step_cycle_speedup"]:.3f}',
                                  f'{r["speedup_vs_b0"]:.3f}', f'{r["speedup_vs_b1"]:.3f}'] for r in rows])
    tex += tex_rows("costrows", [[r["stage"], r["mapped_core"], f'{r["cell_area_library_units"]:,.1f}',
                                 f'{r["area_over_b0_pct"]:.3f}', f'{r["arrival_ns"]:.4f}',
                                 f'+{r["setup_slack_ns"]:.6f}', f'{r["speedup_per_area_vs_b1"]:.3f}'] for r in rows])
    tex += tex_rows("isarows", [[r["stage"], f'{r["memory_instructions"]/1e6:.2f}',
                                f'{r["mac_per_instruction"]:.3f}', f'{r["memory_instructions_per_mac"]:.3f}',
                                f'{r["custom_percent"]:.2f}', f'{r["executable_code_bytes"]:,}'] for r in rows])
    runs = summary("cvw/kernel-windows")["runs"]
    kernel_rows = []
    for fixture, label in [("scalar_dot/K=16", "Dot, $K=16$"), ("scalar_dot/K=320", "Dot, $K=320$"),
                           ("baseline/node:4", "Pointwise 4"), ("baseline/node:8", "Depthwise 8")]:
        metrics = []
        for stage in ("B1", "X1", "X2"):
            run = runs[stage]
            assert run["spike_counts_verified"]
            key = fixture.replace("scalar_dot", "xqmac8_dot") if stage != "B1" else fixture
            m, = [r for r in run["rows"] if r["fixture"] == key]
            assert m["check"]["status"] == 0 and m["check"]["guards"] and m["check"]["first_difference"] is None
            metrics.append(m)
        assert all(m["inputs_sha256"] == metrics[0]["inputs_sha256"] and m["output_sha256"] == metrics[0]["output_sha256"]
                   and m["outputs"] == metrics[0]["outputs"] for m in metrics)
        items = [label, f'{metrics[0]["outputs"]:,}']
        for field in ("instructions", "cycles"):
            items.extend(f'{m[field]/m["outputs"]:,.3f}' if m["outputs"] > 1 else f'{m[field]:,}' for m in metrics)
        kernel_rows.append(items)
    tex += tex_rows("kernelrows", kernel_rows)
    with (RESULTS / "profiling/hardware-progression/operators.csv").open() as stream:
        operators = list(csv.DictReader(stream))
    shares = []
    for index, (row, stage) in enumerate(zip(rows[1:], ("B1", "X1.4", "X2.3", "X3", "X4", "X5"))):
        counts = {r["family"]: int(r["instructions"]) for r in operators if r["stage"] == stage}
        families = [counts["Pointwise convolution"], counts["Depthwise 3x3"] + counts["Depthwise 5x5"],
                    counts["Stem convolution"]]
        percentages = [f'{100 * n / row["retired_instructions"]:.3f}' for n in families]
        shares.append("/".join([row["stage"], str(5 - index), *percentages]))
    tex += r"\newcommand{\operatorshares}{" + ",".join(shares) + "}\n"
    main_fields = ["stage", "mapped_core", "retired_instructions", "rtl_cycles", "cpi", "step_cycle_speedup",
                   "speedup_vs_b0", "speedup_vs_b1", "cell_area_library_units", "area_over_b0_pct",
                   "arrival_ns", "setup_slack_ns", "speedup_per_area_vs_b1", "target_period_ns",
                   "instruction_reduction_vs_b0_pct"]
    fields = main_fields + [name for name in rows[0] if name not in main_fields]
    with (HERE / "performance-cost.csv").open("w", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    (HERE / "measurements.tex").write_text(tex)


if __name__ == "__main__":
    main()
