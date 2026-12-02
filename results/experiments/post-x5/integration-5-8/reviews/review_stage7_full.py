"""Recheck Stage 7's published tables against raw simulator outputs without importing its tools."""

import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import re

ORACLE = "6df1afb3691f347c05e8e671989c0c2121a6a295ec52a38b11c1422db03e070e"
SEED = "656c4935ee43649bf2d57b7b82e4394ea1c9a528b6c0c63148b8c787362d976b"
REFERENCE = {
    ("B1", 16): 1679179098,
    ("original", 16): 239303116,
    ("mixed", 16): 228185786,
    ("mixed", 64): 219802800,
}
PARTITION = [
    "retire_busy",
    "no_retire_lsu_only",
    "no_retire_ifu_only",
    "no_retire_ifu_lsu",
    "no_retire_other_global",
    "no_retire_decode_wait",
    "no_retire_flush",
    "no_retire_residual",
]


def load(p):
    return json.loads(p.read_bytes())


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def table(p):
    with p.open(newline="") as f:
        return list(csv.DictReader(f))


def require(test, reason):
    if not test:
        raise ValueError(reason)


def matched(x, y):
    return math.isclose(float(x), float(y), rel_tol=2e-14, abs_tol=1e-15)


def run(snapshot, stage5_root, allow_pending):
    base = snapshot / "results/experiments/post-x5"
    s = base / "stage-7"
    workloads = load(s / "workloads.json")
    historical_runs = {
        "B1": load(base / "stage-1/receipts/B1/run.json"),
        "original": load(base / "stage-1/receipts/X5/run.json"),
        "mixed": load(base / "stage-4/full-rtl/mixed-wsl-a01/runs/run.json"),
    }
    sweep = table(s / "memory_latency_sweep.csv")
    ops = {
        (r["policy"], int(r["dcache_kib"]), int(r["extra_ram_wait_cycles"]), r["symbol"]): r
        for r in table(s / "memory_latency_operators.csv")
    }
    family_rows = table(s / "memory_latency_families.csv")
    data = {}
    sources = {}
    repeats = []
    for folder in sorted((s / "receipts").iterdir()):
        if not (folder / "validation.json").exists():
            continue
        r = load(folder / "runs/run.json")
        v = load(folder / "validation.json")
        if v["status"] != "PASS":
            continue
        key = (v["policy"], int(v["capacity_kib"]), int(v["delay"]))
        require(key[:2] in REFERENCE and key[2] in (0, 5, 10, 20), str(key))
        p, cap, delay = key
        ins = folder / "inputs"
        out = folder / "runs"
        raw = load(out / "events.json")
        total = raw["total"]
        units = raw["units"]
        capture = load(ins / "capture.json")
        contract = load(ins / "contract.json")
        work = contract[v["core"]]
        sw = workloads[p]
        historical = historical_runs[p]
        require(
            r["elf_sha256"] == historical["elf_sha256"]
            and work == historical["workload"]
            and r["contract_sha256"] == historical["contract_sha256"],
            "matched historical program and invocation",
        )
        info = load(ins / "units.json")
        require(
            r["status"] == "PASS"
            and r["workload"] == work
            and sha(ins / "contract.json") == r["contract_sha256"],
            "contract",
        )
        require(
            r["elf_sha256"] == sw["elf_sha256"] == work["elf_sha256"]
            and capture["input_sha256"] == SEED
            and v["capture_id"] == capture["capture_id"] == sw["capture_id"],
            "ELF/capture",
        )
        require(
            sha(ins / "units.txt") == r["profile_units_sha256"] == capture["unit_map_sha256"]
            and sha(ins / "units.json") == capture["metadata_sha256"]
            and len(units) == len(info) == len(sw["units"]) == 64,
            "PCs",
        )
        require(
            sha(out / "output.bin") == ORACLE == r["output_sha256"]
            and r["output_bytes_compared"] == (out / "output.bin").stat().st_size == 1000,
            "oracle",
        )
        require(
            sha(out / "events.json") == r["events_sha256"] == v["events_sha256"]
            and r["simulator_sha256"] == r["expected_simulator_sha256"] == v["simulator_sha256"],
            "event/sim identity",
        )
        hardware = s / "hardware" / f"{v['core']}-k{cap}-l{delay}"
        config = load(hardware / "integration.json")
        build = load(hardware / "build.json")
        zero = load(s / "hardware" / f"{v['core']}-k{cap}-l0" / "integration.json")
        active = "config/" + config["configuration"] + "/config.vh"
        require(
            zero["files_sha256"] | {active: config["config_sha256"]} == config["files_sha256"]
            and zero["stage7_baseline_integration_sha256"]
            == config["stage7_baseline_integration_sha256"]
            and config["stage7_configured_ram_latency"] == delay,
            "non-delay source mismatch",
        )
        require(
            config == r["integration"]
            and config["config_sha256"] == v["config_sha256"]
            and build["integration_sha256"] == sha(hardware / "integration.json")
            and build["simulator_sha256"] == r["simulator_sha256"]
            and build["status"] == "PASS",
            "source identity",
        )
        require(
            raw["geometry"]
            == dict(
                i_ways=4,
                i_sets=64,
                i_line_bytes=64,
                d_ways=4,
                d_sets=4 * cap,
                d_line_bytes=64,
                ahb_bits=64,
                ram_base=2147483648,
                ram_bytes=134217728,
                ram_latency=delay,
                bpred=1,
            ),
            "geometry",
        )
        require(
            total["instructions"] == int(work["expected_instructions"]) == sw["instructions"]
            and total["cycles"] == int(r["metrics"]["cycles"]) == v["cycles"],
            "retirement/cycles",
        )
        require(
            "entry commit inclusive to caller return-site commit exclusive"
            in r["metrics"]["scope"],
            "boundary",
        )
        for row in [total, *units]:
            require(
                sum(row[name] for name in PARTITION) == row["cycles"]
                and row["retire_busy"] == row["instructions"],
                "partition",
            )
        require(
            all(sum(row[k] for row in units) <= n for k, n in total.items()),
            "overlapping operators",
        )
        for dataunit, metadata, ref in zip(units, info, sw["units"], strict=True):
            require(
                dataunit["instructions"] == metadata["instructions"] == ref["instructions"]
                and (metadata["entry"], metadata["return_pc"]) == (ref["entry"], ref["return_pc"]),
                "operator PC/retirements",
            )
        if p != "B1":
            custom = load(out / "custom-metrics.json") | load(out / "bank-metrics.json")
            require(custom == work["custom_instructions"], "custom counts")
            for name, n in custom.items():
                exact = {"xpostinc_load": "xldpi", "xpostinc_store": "xsbpi"}.get(name, name)
                require(int(n) == sw["custom_forms"][exact], "individual retirements")
        log = (out / "simulation.log").read_text()
        require(
            "SUCCESS! All tests ran without failures." in log
            and "Unexpected trap pc=" not in log
            and work["pass_text"] in log,
            "target exit",
        )
        waits, wb = map(
            int,
            re.findall(r"STAGE7 RAM wait_edges=(\d+) committed_write_strobe_bytes=(\d+)", log)[0],
        )
        require(waits == v["ram_wait_edges"] and wb == v["write_strobe_bytes"], "passive observer")
        # Match every zero-control counter within its historical scope.
        if delay == 0:
            require(total["cycles"] == REFERENCE[p, cap], "historical cycles")
            if p == "B1":
                hist = base / "stage-1/receipts/B1/events.json"
            elif p == "original":
                hist = base / "stage-1/receipts/X5/events.json"
            elif cap == 16:
                hist = base / "stage-4/full-rtl/mixed-wsl-a01/runs/events.json"
            else:
                hist = stage5_root / "remote/attempts/mixed-64-a01/runs/events.json"
            reference = load(hist)
            require(
                reference["total"] == total and (p == "B1" or sha(hist) == r["events_sha256"]),
                "complete zero-delay control",
            )
        signature = (
            r["events_sha256"],
            v["ram_wait_edges"],
            v["write_strobe_bytes"],
            r["simulator_sha256"],
            r["elf_sha256"],
            r["contract_sha256"],
        )
        if key in data:
            require(signature == sources[key], "independent repeat")
            repeats.append(dict(key=key, attempt=folder.name, events_sha256=signature[0]))
        else:
            sources[key] = signature
            data[key] = (total, units, info, waits, wb)
    missing = [
        key for key in [(p, k, d) for p, k in REFERENCE for d in (0, 5, 10, 20)] if key not in data
    ]
    qualified = not missing and any(r["key"] == ("mixed", 16, 20) for r in repeats)
    require(allow_pending or qualified, "required sweep/repeat incomplete")
    planned = {(p, k, d) for (p, k) in REFERENCE for d in (0, 5, 10, 20)}
    require(
        len(sweep) == len(planned)
        and {(r["policy"], int(r["dcache_kib"]), int(r["extra_ram_wait_cycles"])) for r in sweep}
        == planned,
        "published matrix shape",
    )
    require(len(ops) == 64 * len(data), "published operator coverage")
    for row in sweep:
        key = (row["policy"], int(row["dcache_kib"]), int(row["extra_ram_wait_cycles"]))
        if key in missing:
            require(row["status"] != "PASS" and not row["cycles"], "missing cell with measurements")
            continue
        p, k, d = key
        total, units, info, waits, wb = data[key]
        require(
            row["status"] == "PASS"
            and int(row["logical_macs"]) == workloads[p]["logical_macs"]
            and int(row["memory_instructions"]) == workloads[p]["memory_instructions"]
            and all(int(row[n]) == v for n, v in total.items())
            and int(row["ram_wait_edges"]) == waits
            and int(row["actual_write_strobe_bytes"]) == wb,
            "CSV and raw totals",
        )
        require(
            row["events_sha256"] == sources[key][0] and row["elf_sha256"] == sources[key][4],
            "published evidence identity",
        )
        z = data[p, k, 0][0]
        require(
            matched(row["slowdown_vs_zero"], total["cycles"] / z["cycles"])
            and matched(row["cpi"], total["cycles"] / total["instructions"]),
            "ratios",
        )
        if ("B1", 16, d) in data:
            require(
                matched(
                    row["speedup_vs_b1_same_delay"],
                    data["B1", 16, d][0]["cycles"] / total["cycles"],
                ),
                "B1 same delay",
            )
        for i, (counts, unit) in enumerate(zip(units, info, strict=True)):
            rr = ops[(*key, unit["symbol"])]
            require(
                all(int(rr[n]) == v for n, v in counts.items())
                and matched(
                    rr["slowdown_vs_zero"], counts["cycles"] / data[p, k, 0][1][i]["cycles"]
                ),
                "CSV operator",
            )
        families = [
            f
            for f in family_rows
            if (f["policy"], int(f["dcache_kib"]), int(f["extra_ram_wait_cycles"])) == key
        ]
        require(
            all(sum(int(f[name]) for f in families) == value for name, value in total.items()),
            "family partition",
        )
    paired = table(s / "matched_contrasts.csv")
    slopes = table(s / "finite_differences.csv")
    require(
        allow_pending or (len(paired) == 20 and len(slopes) == 12),
        "complete contrast/slope coverage",
    )
    for row in paired:
        d = int(row["extra_ram_wait_cycles"])
        a = data[row["reference_policy"], int(row["reference_dcache_kib"]), d]
        b = data[row["candidate_policy"], int(row["candidate_dcache_kib"]), d]
        require(
            int(row["cycles_saved"]) == a[0]["cycles"] - b[0]["cycles"]
            and matched(row["cycle_speedup"], a[0]["cycles"] / b[0]["cycles"])
            and int(row["delta_ram_wait_edges"]) == b[3] - a[3],
            "paired cells",
        )
    for row in slopes:
        p = row["policy"]
        k = int(row["dcache_kib"])
        lo = int(row["from_delay"])
        hi = int(row["to_delay"])
        delta = data[p, k, hi][0]["cycles"] - data[p, k, lo][0]["cycles"]
        require(
            delta == int(row["cycle_delta"])
            and matched(delta / (hi - lo), row["cycles_per_additional_wait_cycle"]),
            "slopes",
        )
    invariants = (
        "d_read_fills",
        "d_write_fills",
        "d_writebacks",
        "i_fills",
        "ahb_read_beats",
        "ahb_write_beats",
        "load_use",
        "store_load_interlock",
    )
    for (policy, cap, delay), (total, _, _, waits, _) in data.items():
        zero_total = data[policy, cap, 0][0]
        require(
            all(total[name] == zero_total[name] for name in invariants),
            "reported invariant counters",
        )
        if delay:
            require(
                waits == delay * (total["ahb_read_beats"] + total["ahb_write_beats"]),
                "reported positive-delay in-window wait",
            )
    anchors = {
        f"{policy}-{cap}": {
            d: data[policy, cap, d][0]["cycles"] for d in (0, 5, 10, 20) if (policy, cap, d) in data
        }
        for policy, cap in REFERENCE
    }
    return dict(
        status="PASS" if qualified else "INTERIM",
        verified_cycle_matrix=anchors,
        zero_to_twenty_invariant_fields=list(invariants),
        checked_cells=len(data),
        raw_attempts=len(data) + len(repeats),
        verified_operator_rows=len(ops),
        verified_paired_contrasts=len(paired),
        verified_interval_slopes=len(slopes),
        missing=missing,
        repeats=repeats,
        stage5_mixed64_zero_event_digest=sources.get(("mixed", 64, 0), (None,))[0],
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("stage5_evidence", type=Path)
    parser.add_argument("--interim", action="store_true")
    args = parser.parse_args()
    print(json.dumps(run(args.snapshot, args.stage5_evidence, args.interim), indent=2))
