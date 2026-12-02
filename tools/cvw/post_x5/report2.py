"""Revalidate snapshot receipts and export Stage 2 comparison data and figures."""

import argparse
from collections import defaultdict
import csv
from hashlib import sha256
from pathlib import Path
import re
import shutil

from tools.cvw import run
from tools.cvw.post_x5.report import csv_write, fractions
from tools.cvw.post_x5.stage1 import check_events, read, require
from tools.cvw.post_x5.stage2 import B1_ALT, DEFAULT, POINTS, ROOT, STAGE1, SWEEPS, references, verify_model

OUTPUT = ROOT / "results/experiments/post-x5/stage-2"


def verify_config(attempt, key, geometry, checkpoint, receipt, historical):
    config = attempt / "configs" / f"{key}.vh"
    measured = receipt["integration"]
    archived = historical["integration"]
    require(measured["stage2_geometry_id"] == key and measured["stage2_geometry"] == geometry.describe(),
            f"{key} integration geometry differs")
    selected = f"config/{measured['configuration']}/config.vh"
    require(run.digest(config) == measured["config_sha256"] == measured["files_sha256"][selected],
            f"{key} configuration file changed")
    for field in ("configuration", "wally_revision", "monitor_sha256", "testbench_sha256"):
        require(measured[field] == archived[field], f"{key} changed {field}")
    require({k: v for k, v in measured["files_sha256"].items() if k != selected} ==
            {k: v for k, v in archived["files_sha256"].items() if k != selected},
            f"{key} changed another overlay file")
    text = config.read_text()
    for name, value in geometry.parameters.items():
        pat = rf"(\blocalparam\s+{name}\s*=\s*32'd)({value})(;)"
        text, count = re.subn(pat, lambda m: f"{m[1]}{DEFAULT.parameters[name]}{m[3]}", text)
        require(count == 1, f"{checkpoint} did not elaborate selected cache parameter {name}")
    require(sha256(text.encode()).hexdigest() == archived["config_sha256"] == measured["stage2_base_config_sha256"],
            f"{key} changed more than its three D-cache fields")


def accept(attempt, key, geometry, refs, unit_info):
    checkpoint = key.split("-", 1)[0]
    raw_path = attempt / "runs" / key
    model = verify_model(checkpoint, geometry, raw_path, refs, unit_info if checkpoint == "X5" else None)
    receipt = read(raw_path / "run.json")
    payload = read(raw_path / "events.json")
    prior = refs[checkpoint][2]
    verify_config(attempt, key, geometry, checkpoint, receipt, prior)
    log = (raw_path / "simulation.log").read_text()
    require("SUCCESS! All tests ran without failures." in log and
            receipt["workload"]["pass_text"] in log and "Unexpected trap" not in log, f"{key} incomplete")
    require(all(int(receipt["metrics"][k]) == payload["total"][k] for k in ("cycles", "instructions")),
            f"{key} counter accounting changed")
    if checkpoint == "X5":
        require(run.digest(attempt / "x5-units.txt") == receipt["profile_units_sha256"] ==
                prior["profile_units_sha256"], f"{key} operator map differs")
    fixture = attempt / "fixtures" / key
    smoke = read(fixture / "events.json")
    smoke_row = smoke["total"]
    check_events(smoke_row, directed=True)
    require(smoke["geometry"] == geometry.elaborated and
            smoke_row["d_write_fills"] >= geometry.ways + 3 and smoke_row["d_writebacks"] >= 1 and
            smoke_row["ahb_write_bytes"] == smoke_row["d_writebacks"] * geometry.line_bytes and
            (fixture / "correct-output.bin").read_bytes() == bytes((i ^ 0x5a) & 255 for i in range(1000)),
            f"{key} fixture validation failed")
    fixture_record = read(fixture / "verification.json")
    require(all(row["status"] == "PASS" for row in fixture_record["cases"].values()),
            f"{key} smoke rejection gates failed")
    return model, payload, receipt


def mirror(attempt, key, dest, name):
    for directory, files in (
        ("runs", ("run.json", "events.json", "simulation.log", "output.bin", "metrics.json",
                  "custom-metrics.json", "bank-metrics.json")),
        ("fixtures", ("events.json", "verification.json")),
    ):
        source = attempt / directory / key
        target = dest / "receipts" / name / directory
        target.mkdir(parents=True, exist_ok=True)
        for filename in files:
            if (source / filename).is_file():
                shutil.copyfile(source / filename, target / filename)
    shutil.copyfile(attempt / "fixtures" / f"{key}.S", dest / "receipts" / name / "fixture.S")


def flatten(key, geometry, stats, reference, receipt):
    counts = fractions(stats)
    return dict(
        point=key, capacity_kib=geometry.capacity_kib, ways=geometry.ways,
        line_bytes=geometry.line_bytes, sets=geometry.sets, status="PASS",
        baseline_cycles=reference, **stats, **counts,
        cycle_speedup=reference / stats["cycles"],
        cycle_reduction=1 - stats["cycles"] / reference,
        d_wait_share=stats["d_cache_wait"] / stats["cycles"],
        d_fill_line_bytes=counts["d_fills"] * geometry.line_bytes,
        d_writeback_line_bytes=stats["d_writebacks"] * geometry.line_bytes,
        configuration_sha256=receipt["integration"]["config_sha256"],
        elf_sha256=receipt["elf_sha256"], output_sha256=receipt["output_sha256"],
    )


def family_rows(checkpoint, payload, units, family_by_node, line_bytes):
    total = payload["total"]
    by_family = defaultdict(lambda: dict.fromkeys(total, 0))
    for unit, row in zip(units, payload["units"]):
        families = sorted({family_by_node[node] for node in unit["nodes"]})
        tally = by_family[" + ".join(families)]
        for key, value in row.items():
            tally[key] += value
    by_family["Invocation overhead"] = {
        key: value - sum(row[key] for row in by_family.values()) for key, value in total.items()
    }
    require(sum(row["cycles"] for row in by_family.values()) == total["cycles"] and
            all(row["cycles"] >= 0 for row in by_family.values()), "operator windows do not reconcile")
    return [
        dict(point=checkpoint, family=family, **row, cycle_share=row["cycles"] / total["cycles"],
             d_fill_line_bytes=line_bytes * sum(row[key] for key in
                ("d_read_fills", "d_write_fills", "d_unclassified_fills")))
        for family, row in sorted(by_family.items())
    ]


def plot(dest, data):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import PercentFormatter, ScalarFormatter

    plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False,
                         "pdf.fonttype": 42, "svg.hashsalt": "post-x5-stage2", "svg.fonttype": "none"})
    axes = [
        ("capacity", "capacity_kib", "D-cache capacity (KiB)"),
        ("associativity", "ways", "D-cache associativity (ways)"),
        ("line_size", "line_bytes", "D-cache line size (bytes)"),
    ]

    def figure(metrics, name):
        fig, cells = plt.subplots(len(metrics), 3, figsize=(7.3, 2.35 * len(metrics)),
                                  squeeze=False, layout="constrained", sharey="row")
        for row, (metric, ylabel, factor, color) in zip(cells, metrics):
            for ax, (axis, field, _) in zip(row, axes):
                points = [data[g.label] for g in SWEEPS[axis] if g.label in data]
                xs = [p[field] for p in points]
                ax.plot(xs, [p[metric] / factor for p in points], "o-", color=color, linewidth=1.7)
                if DEFAULT.label in data:
                    base = data[DEFAULT.label]
                    ax.axhline(base[metric] / factor, color="#65717c", linewidth=.8, linestyle="--")
                    ax.scatter(base[field], base[metric] / factor, marker="D", s=22, color="#394853", zorder=4)
                ax.set_xscale("log", base=2)
                ax.set_xticks(xs)
                ax.xaxis.set_major_formatter(ScalarFormatter())
                ax.grid(axis="y", color="#e1e5e9")
                ax.set_axisbelow(True)
                if metric == "d_fills_per_access":
                    ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=1))
            row[0].set_ylabel(ylabel)
        for ax, (_, _, xlabel) in zip(cells[-1], axes):
            ax.set_xlabel(xlabel)
        for ext, metadata in (
            ("pdf", {"CreationDate": None, "ModDate": None}), ("svg", {"Date": None}), ("png", None)
        ):
            fig.savefig(dest / f"{name}.{ext}", dpi=240, metadata=metadata)
        plt.close(fig)

    figure([("cycle_speedup", "Speedup vs default (×)", 1, "#335f8a")], "cache-speedup")
    figure([("d_fills_per_access", "Fills / D-cache access", 1, "#b44826"),
            ("d_cache_wait", "D-cache wait (million cycles)", 1e6, "#21806f")], "cache-misses-and-wait")
    figure([("d_fill_line_bytes", "D-cache fills (MiB)", 2**20, "#b44826"),
            ("d_writeback_line_bytes", "D-cache writebacks (MiB)", 2**20, "#335f8a")], "cache-traffic")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sweep", type=Path)
    parser.add_argument("--repeat", type=Path)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--no-plots", action="store_true")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    manifest = read(args.sweep / "run_manifest.json")
    refs = references()
    x5_base = refs["X5"][3]["total"]["cycles"]
    b1_base = refs["B1"][3]["total"]["cycles"]
    units = read(args.sweep / "x5-units.json")["units"]
    with (ROOT / "results/profiling/hardware-progression/nodes.csv").open() as stream:
        family_by_node = {int(row["node"]): row["family"] for row in csv.DictReader(stream) if row["stage"] == "X5"}
    measured = {}
    families = []
    raw = {}
    for key, geometry in [(f"X5-{g.label}", g) for g in POINTS] + [(f"B1-{B1_ALT.label}", B1_ALT)]:
        result = manifest["runs"][key]
        if result["status"] != "PASS":
            continue
        accepted, payload, receipt = accept(args.sweep, key, geometry, refs, units)
        require(accepted["events_sha256"] == result["events_sha256"], f"{key} supervisor record differs")
        raw[key] = accepted
        if key.startswith("X5"):
            measured[geometry.label] = flatten(key, geometry, payload["total"], x5_base, receipt)
            families.extend(family_rows(key, payload, units, family_by_node, geometry.line_bytes))
        else:
            b1 = [flatten(f"B1-{DEFAULT.label}", DEFAULT, refs["B1"][3]["total"], b1_base, refs["B1"][2]),
                  flatten(key, geometry, payload["total"], b1_base, receipt)]
            csv_write(args.output / "cache_b1_contrast.csv", b1)
        mirror(args.sweep, key, args.output, key)
    results = [measured.get(g.label, dict(point=f"X5-{g.label}", capacity_kib=g.capacity_kib, ways=g.ways,
                    line_bytes=g.line_bytes, sets=g.sets, status=manifest["runs"][f"X5-{g.label}"]["status"]))
                 for g in POINTS]
    csv_write(args.output / "cache_sweep.csv", results, list(dict.fromkeys(k for row in results for k in row)))
    if families:
        csv_write(args.output / "cache_operator_families.csv", families)
    if measured and not args.no_plots:
        plot(args.output, measured)
    winner = min(measured, key=lambda name: (measured[name]["cycles"], name != DEFAULT.label, name)) if measured else None
    repeat_ok = False
    repeat_manifest = None
    if args.repeat:
        repeat_manifest = read(args.repeat / "run_manifest.json")
        require(winner and len(measured) == len(POINTS), "full sweep required to verify winner")
        key = f"X5-{winner}"
        geometry = next(g for g in POINTS if g.label == winner)
        result, _, _ = accept(args.repeat, key, geometry, refs, units)
        repeat_ok = (repeat_manifest["status"] == "PASS" and
                     result["events_sha256"] == raw[key]["events_sha256"] ==
                     repeat_manifest["runs"][key]["events_sha256"])
        require(repeat_ok, "winner repeat differs from its original run")
        mirror(args.repeat, key, args.output, f"{key}-repeat")
    stage = ("PASS" if manifest["status"] == "PASS" and repeat_ok and len(raw) == 11
             else "RUNNING" if manifest["status"] == "RUNNING" else "PARTIAL")
    if repeat_ok:
        base = measured[DEFAULT.label]
        best = measured[winner]
        comparison = {
            "default": base, "winner": best, "default_events_sha256": raw[base["point"]]["events_sha256"],
            "winner_events_sha256": raw[best["point"]]["events_sha256"], "identical_winner_repeat": True,
            "simulated_cycles_saved": base["cycles"] - best["cycles"],
            "capacity_cycles_nondominated": [
                a["point"] for a in measured.values()
                if not any(b["capacity_kib"] <= a["capacity_kib"] and b["cycles"] <= a["cycles"]
                           and (b["capacity_kib"], b["cycles"]) != (a["capacity_kib"], a["cycles"])
                           for b in measured.values())
            ],
        }
        run.write_json(args.output / "winner_comparison.json", comparison)
    shutil.copyfile(args.sweep / "cache_configurations.json", args.output / "cache_configurations.json")
    config_dir = args.output / "configs"
    config_dir.mkdir(exist_ok=True)
    for config in (args.sweep / "configs").glob("*.vh"):
        shutil.copyfile(config, config_dir / config.name)
    run.write_json(args.output / "run_manifest.json", dict(
        stage=2, status=stage, sweep=manifest, repeat=repeat_manifest, validated=raw,
        fastest_measured=winner, repeated_identically=repeat_ok,
        accepted_stage1_manifest_sha256=run.digest(STAGE1 / "run_manifest.json")))
    print(stage, "verified", len(raw), "full-model sweep runs; fastest measured", winner)


if __name__ == "__main__":
    main()
