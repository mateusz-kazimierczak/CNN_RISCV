"""Validate collected Stage 1 receipts and export tables and figures."""

import argparse
from collections import defaultdict
import csv
from pathlib import Path
import shutil

from tools.cvw import run
from tools.cvw.post_x5.stage1 import CHECKPOINTS, GEOMETRY, ROOT, check_events, read, require

ORDER = ("B1", "X1", "X2", "X3", "X4", "X5")
EVIDENCE = ROOT / "results/experiments/post-x5/stage-1"
COLORS = ("#365b8c", "#b44826", "#21806f", "#aa7922", "#705b92", "#71808d")


def csv_write(path, rows, fields=None):
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields or list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def fractions(row):
    d_fills = sum(row[name] for name in ("d_read_fills", "d_write_fills", "d_unclassified_fills"))
    d_accesses = row["d_read_accesses"] + row["d_write_accesses"]
    return dict(
        cpi=row["cycles"] / row["instructions"],
        d_accesses=d_accesses,
        d_fills=d_fills,
        d_fills_per_access=d_fills / d_accesses if d_accesses else None,
        i_fills_per_access=row["i_fills"] / row["i_accesses"] if row["i_accesses"] else None,
        d_mpki=1000 * d_fills / row["instructions"],
        i_mpki=1000 * row["i_fills"] / row["instructions"],
        memory_wait_union=row["lsu_wait"] + row["ifu_wait"] - row["ifu_lsu_overlap"],
        packed_mac_retirements_per_cycle=(row["xqmac8"] + row["xdwmac8"]) / row["cycles"],
        requant_retirements_per_cycle=row["xrequant"] / row["cycles"],
    )


def checkpoint_reference(name):
    prefix, _, historical = CHECKPOINTS[name]
    contract = ROOT / "tools/cvw" / (f"{prefix}_workloads.json" if prefix else "workloads.json")
    archived = read(ROOT / f"results/cvw/{historical}/summary.json")["runs"][name]
    return contract, archived


def save_receipt(attempt, label, destination):
    source = attempt / "runs" / label
    target = destination / "receipts" / label
    target.mkdir(parents=True, exist_ok=True)
    for key in (
        "run.json", "events.json", "simulation.log", "metrics.json",
        "custom-metrics.json", "bank-metrics.json", "output.bin",
    ):
        if (source / key).is_file():
            shutil.copyfile(source / key, target / key)


def verify(label, attempt, result):
    name = label.removesuffix("-repeat")
    contract_path, archived = checkpoint_reference(name)
    contract = read(contract_path)
    work = contract[name]
    raw = attempt / "runs" / label
    rec = read(raw / "run.json")
    payload = read(raw / "events.json")
    row = payload["total"]
    require(result["events_sha256"] == rec["events_sha256"] == run.digest(raw / "events.json"), f"{label} event digest differs")
    require(rec["status"] == "PASS" and rec["configuration"] == name, f"{label} incomplete")
    require(run.digest(contract_path) == rec["contract_sha256"] and work == rec["workload"], f"{label} contract differs")
    require(rec["elf_sha256"] == work["elf_sha256"] == archived["elf_sha256"], f"{label} ELF differs")
    require(rec["output_bytes_compared"] == 1000 and (raw / "output.bin").stat().st_size == 1000 and
            run.digest(raw / "output.bin") == rec["output_sha256"] == contract["expected_output_sha256"],
            f"{label} output differs")
    require(all(row[k] == int(rec["metrics"][k]) == int(archived[k]) for k in ("cycles", "instructions")),
            f"{label} base metrics differ")
    custom = work.get("custom_instructions", {})
    require(rec["metrics"].get("custom_instructions", {}) == custom == archived.get("custom_instructions", {}),
            f"{label} independent custom counts differ")
    require(all(row[k] == int(custom.get(k, 0)) for k in ("xqmac8", "xrequant", "xdwmac8")),
            f"{label} arithmetic counts differ")
    require(payload["geometry"] == GEOMETRY, f"{label} geometry differs")
    integration = rec["integration"]
    for key in ("configuration", "wally_revision", "config_sha256", "testbench_sha256"):
        require(integration[key] == archived["integration"][key], f"{label} integration {key} differs")
    require(integration["files_sha256"]["testbench/post_x5_events.svh"] ==
            run.digest(Path(__file__).with_name("events.svh")), f"{label} measurement source differs")
    require(rec["simulator_sha256"] == rec["expected_simulator_sha256"], f"{label} simulator changed")
    log = (raw / "simulation.log").read_text()
    require(work["pass_text"] in log and "SUCCESS! All tests ran without failures." in log
            and "Unexpected trap" not in log, f"{label} missing a clean exit")
    check_events(row)
    return payload, rec


def execution_units(main_payload, attempt, destination):
    unit_file = attempt / "x5-units.json"
    window_map = read(unit_file)
    units = window_map["units"]
    counts = main_payload["units"]
    total = main_payload["total"]
    reference = read(ROOT / "results/profiling/X5/summary.json")
    require(window_map["elf_sha256"] == reference["elf_sha256"] and
            window_map["capture_id"] == reference["capture_id"], "X5 window identity changed")
    require(run.digest(attempt / "x5-units.txt") == read(attempt / "runs/X5/run.json")["profile_units_sha256"],
            "X5 window map changed")
    require(len(units) == len(counts) == 64, "X5 coverage differs")
    with (ROOT / "results/profiling/hardware-progression/nodes.csv").open() as stream:
        family_by_node = {int(row["node"]): row["family"] for row in csv.DictReader(stream) if row["stage"] == "X5"}
    remainder = total.copy()
    rows = []
    by_family = defaultdict(lambda: dict.fromkeys(total, 0))
    for unit, row, expected in zip(units, counts, reference["units"]):
        require(unit["symbol"] == expected["symbol"] and unit["nodes"] == expected["nodes"] and
                row["instructions"] == unit["spike_instructions"] ==
                int(expected["metrics"]["instructions"]["value"]),
                f"{unit['symbol']} Spike retirements or execution unit identity differ")
        for key in remainder:
            remainder[key] -= row[key]
        check_events(row, whole_invocation=False)
        families = sorted({family_by_node[x] for x in unit["nodes"]})
        family = families[0] if len(families) == 1 else "Fused " + " + ".join(families)
        rows.append(dict(unit_id=unit["unit_id"], symbol=unit["symbol"], family=family,
                         nodes=" ".join(map(str, unit["nodes"])), **row))
        for key in row:
            by_family[family][key] += row[key]
    require(all(value >= 0 for value in remainder.values()), "operator windows overlap")
    overhead = "Invocation overhead"
    rows.append(dict(unit_id="overhead", symbol="a0_invoke", family=overhead, nodes="", **remainder))
    by_family[overhead] = remainder
    keys = ("cycles", "instructions")
    records = [
        dict(family=family, **row, **{f"{key}_share": row[key] / total[key] for key in keys})
        for family, row in sorted(by_family.items(), key=lambda item: -item[1]["cycles"])
    ]
    require(all(sum(row[key] for row in rows) == total[key] for key in total), "X5 operator accounting differs")
    csv_write(destination / "operator_counters.csv", rows)
    csv_write(destination / "operator_families.csv", records)
    return records


def x5_cross_checks(row):
    mix = read(ROOT / "results/profiling/X5/summary.json")["inference"]["mix"]
    for name, spike_name in (
        ("d_read_accesses", "load"), ("d_write_accesses", "store"), ("branches", "conditional_branch")
    ):
        require(row[name] == int(mix[spike_name]["value"]), f"Spike cross-check failed for {name}")
    require(row["uncached_i_address_beats"] == row["uncached_d_address_beats"] == 0,
            "X5 has uncached traffic, which needs separate AHB accounting")
    fills = fractions(row)["d_fills"] + row["i_fills"]
    for direction, lines in (("read", fills), ("write", row["d_writebacks"])):
        require(row[f"ahb_{direction}_transactions"] == lines and
                row[f"ahb_{direction}_beats"] == lines * 8 and
                row[f"ahb_{direction}_bytes"] == lines * 64,
                f"X5 AHB {direction} traffic does not reconcile with line events")


def plot(destination, measured, operators):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import PercentFormatter

    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.spines.top": False,
                         "axes.spines.right": False, "pdf.fonttype": 42, "svg.fonttype": "none",
                         "svg.hashsalt": "cvw-stage-1"})

    def save(figure, name):
        for ext in ("pdf", "svg", "png"):
            metadata = {"CreationDate": None, "ModDate": None} if ext == "pdf" else {"Date": None} if ext == "svg" else None
            figure.savefig(destination / f"{name}.{ext}", dpi=240, metadata=metadata)
        plt.close(figure)

    labels = list(measured)
    data = [measured[label] for label in labels]
    x = list(range(len(labels)))

    def format_axis(ax, ylabel):
        ax.set(ylabel=ylabel, xticks=x, xticklabels=labels)
        ax.grid(axis="y", color="#dedfe3", alpha=.7)
        ax.set_axisbelow(True)

    fig, axs = plt.subplots(1, 2, figsize=(6.8, 2.4), layout="constrained")
    axs[0].bar(x, [p["cycles"] / 1e6 for p in data], color=COLORS[0])
    format_axis(axs[0], "Simulated cycles (million)")
    axs[1].bar(x, [p["cpi"] for p in data], color=COLORS[2])
    format_axis(axs[1], "Cycles per retired instruction")
    save(fig, "cycles-cpi")

    fig, axs = plt.subplots(2, 3, figsize=(7.3, 4.2), sharex=True, layout="constrained")
    for row, prefix, scale, color, ylabel in (
        (axs[0], "i", 1, COLORS[0], "I-cache fills"),
        (axs[1], "d", 1e6, COLORS[1], "D-cache fills (million)"),
    ):
        for panel, suffix, divisor, label in zip(
            row, ("fills", "mpki", "fills_per_access"), (scale, 1, 1),
            (ylabel, "Fills / 1,000 retirements", "Fills / cache access")
        ):
            panel.bar(x, [p[f"{prefix}_{suffix}"] / divisor for p in data], color=color)
            format_axis(panel, label)
        row[2].yaxis.set_major_formatter(PercentFormatter(1, decimals=4 if prefix == "i" else 1))
    save(fig, "cache-fills")

    fig, axs = plt.subplots(1, 2, figsize=(7.0, 3.1), layout="constrained")
    categories = (
        ("LSU only", ("no_retire_lsu_only",)),
        ("IFU only", ("no_retire_ifu_only",)),
        ("Both waits", ("no_retire_ifu_lsu",)),
        ("Other holds / flush", ("no_retire_other_global", "no_retire_decode_wait", "no_retire_flush")),
        ("Residual", ("no_retire_residual",)),
    )
    for panel, normalized in zip(axs, (False, True)):
        bottom = [0] * len(data)
        for index, (label, keys) in enumerate(categories):
            values = [sum(item[key] for key in keys) / (item["cycles"] if normalized else 1e6) for item in data]
            panel.bar(x, values, bottom=bottom, color=COLORS[index], label=label)
            bottom = [a+b for a, b in zip(bottom, values)]
        format_axis(panel, "Share of invocation cycles" if normalized else "Non-commit cycles (million)")
    handles, names = axs[0].get_legend_handles_labels()
    fig.legend(handles, names, loc="outside lower center", ncols=5, fontsize=7, frameon=False)
    axs[1].yaxis.set_major_formatter(PercentFormatter(1))
    save(fig, "cycle-partition")

    if operators:
        subset_names = {"Pointwise convolution": "Pointwise",
                        "Depthwise 3x3": "Depthwise 3×3",
                        "Depthwise 5x5": "Depthwise 5×5",
                        "Stem convolution": "RGB stem",
                        "FULLY_CONNECTED": "Fully connected"}
        shown = [row for row in operators if row["family"] in subset_names]
        rest = [row for row in operators if row["family"] not in subset_names]
        shown.append(dict(family="Other / overhead",
                          cycles_share=sum(row["cycles_share"] for row in rest),
                          instructions_share=sum(row["instructions_share"] for row in rest)))
        fig, ax = plt.subplots(figsize=(4.4, 2.8), layout="constrained")
        y = list(range(len(shown)))
        ax.barh([a-.18 for a in y], [p["cycles_share"] for p in shown], height=.36, color=COLORS[0], label="Cycles")
        ax.barh([a+.18 for a in y], [p["instructions_share"] for p in shown], height=.36, color=COLORS[1], label="Instructions")
        ax.set(yticks=y, yticklabels=[subset_names.get(p["family"], p["family"]) for p in shown],
               xlabel="Share of X5 invocation")
        ax.invert_yaxis()
        ax.xaxis.set_major_formatter(PercentFormatter(1))
        ax.grid(axis="x", color="#dedfe3", alpha=.7)
        ax.set_axisbelow(True)
        ax.legend(frameon=False, loc="lower right")
        save(fig, "x5-operator-shares")

    fig, axs = plt.subplots(1, 2, figsize=(6.8, 2.8), layout="constrained")
    for ax, per_cycle in zip(axs, (False, True)):
        bottom = [0] * len(data)
        for index, (label, key) in enumerate((("Xqmac8", "xqmac8"), ("Xdwmac8", "xdwmac8"), ("Xrequant", "xrequant"))):
            values = [p[key] / (p["cycles"] if per_cycle else 1e6) for p in data]
            ax.bar(x, values, bottom=bottom, color=COLORS[index], label=label)
            bottom = [a+b for a, b in zip(bottom, values)]
        format_axis(ax, "Retirements per cycle" if per_cycle else "Retirements (million)")
    handles, names = axs[0].get_legend_handles_labels()
    fig.legend(handles, names, loc="outside lower center", ncols=3, frameon=False, fontsize=8)
    save(fig, "arithmetic-retirements")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("attempts", type=Path, nargs="+", help="locally collected attempt roots")
    parser.add_argument("--output", type=Path, default=EVIDENCE)
    parser.add_argument("--no-plots", action="store_true")
    args = parser.parse_args()
    destination = args.output
    destination.mkdir(parents=True, exist_ok=True)
    manifests = {}
    accepted = {}
    verified = {}
    main_attempt = None
    for attempt in args.attempts:
        manifest = read(attempt / "run_manifest.json")
        manifests[attempt.name] = manifest
        for label, item in manifest["runs"].items():
            if item["status"] == "RUNNING" and label not in ("X5", "X5-repeat"):
                raw = attempt / "runs" / label / "run.json"
                if raw.is_file() and (record := read(raw))["status"] == "PASS":
                    # The run writes its receipt atomically after all target
                    # gates. Validate it even if the supervisor has not yet
                    # published its result for this comparison.
                    item = dict(status="PASS", events_sha256=record["events_sha256"])
            if item["status"] != "PASS":
                continue
            require(label not in accepted, f"conflicting accepted receipts for {label}")
            accepted[label] = (attempt, item)
            verified[label], _ = verify(label, attempt, item)
            if label == "X5":
                main_attempt = attempt
    repeat = ({"X5", "X5-repeat"} <= set(accepted) and
              verified["X5"] == verified["X5-repeat"] and
              bool(manifests[main_attempt.name].get("x5_repeat_exact")))
    operators = execution_units(verified["X5"], main_attempt, destination) if main_attempt else []
    if main_attempt:
        x5_cross_checks(verified["X5"]["total"])
        shutil.copyfile(main_attempt / "x5-units.json", destination / "x5_pc_windows.json")
    for label, (attempt, _) in accepted.items():
        save_receipt(attempt, label, destination)
    directed_files = (
        "directed/verification.json", "smoke/X5/verification.json",
        "smoke/X5/events.json", "smoke-unprofiled/X5/verification.json",
    )
    for attempt in args.attempts:
        for name in directed_files:
            if (attempt / name).is_file():
                target = destination / "receipts" / "fixtures" / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(attempt / name, target)
    measured = {}
    rows = []
    _, b1 = checkpoint_reference("B1")
    event_names = [event["name"] for event in read(EVIDENCE / "event_dictionary.json")["events"]]
    for label in ORDER:
        _, archived = checkpoint_reference(label)
        info = dict(checkpoint=label, status="PASS" if label in verified else "UNAVAILABLE",
                    historical_cycles=int(archived["cycles"]), historical_instructions=int(archived["instructions"]),
                    unavailable_reason="" if label in verified else "No accepted Stage 1 run")
        if label in verified:
            row = verified[label]["total"]
            require(set(row) == set(event_names), f"{label} event dictionary does not cover the measured counters")
            measured[label] = row | fractions(row)
            info.update(measured[label], attempt=accepted[label][0].name,
                        cycle_speedup_vs_historical_b1=int(b1["cycles"]) / row["cycles"],
                        cycle_reduction_vs_historical_b1=1 - row["cycles"] / int(b1["cycles"]))
        rows.append(info)
    fields = list(dict.fromkeys([*(k for row in rows for k in row), *event_names]))
    csv_write(destination / "full_model_counters.csv", rows, fields)
    if not args.no_plots and measured:
        plot(destination, measured, operators)
    status = "PARTIAL"
    if repeat and set(measured) == set(ORDER) and operators:
        status = "PASS"
    elif any(manifest["status"] == "RUNNING" for manifest in manifests.values()):
        status = "RUNNING"
    run.write_json(destination / "run_manifest.json", dict(
        stage=1, status=status, x5_repeat_exact=bool(repeat), attempts=manifests,
        accepted={label: {**item, "attempt": attempt.name,
                          "receipt": f"receipts/{label}/run.json",
                          "events": f"receipts/{label}/events.json"}
                  for label, (attempt, item) in accepted.items()},
        evidence_checks=dict(partition_cycle_sum=list(measured), independent_spike_match=list(measured),
                             x5_unit_conservation=bool(operators), x5_spike_memory_branch_and_ahb=bool(main_attempt)),
        outstanding=[label for label in ORDER if label not in measured] + ([] if repeat else ["X5 deterministic repeat"]),
    ))


if __name__ == "__main__":
    main()
