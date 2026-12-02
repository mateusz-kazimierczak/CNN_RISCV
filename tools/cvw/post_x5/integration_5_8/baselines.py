"""Reconcile retained full-model controls used by the parallel experiments."""

import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
EVIDENCE = ROOT / "results/experiments/post-x5"
OUTPUT = EVIDENCE / "integration-5-8"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def check_historical_evidence(baseline):
    for stage, expected in baseline["stages"].items():
        directory = EVIDENCE / f"stage-{stage}"
        inventory = directory / "SHA256SUMS"
        require(
            digest(inventory) == expected["inventory_sha256"],
            f"changed inventory for Stage {stage}",
        )
        entries = inventory.read_text().splitlines()
        require(
            len(entries) == expected["files_verified"],
            f"incomplete Stage {stage} inventory",
        )
        for line in entries:
            expected_hash, filename = line.split("  ", 1)
            require(
                digest(directory / filename) == expected_hash,
                f"changed Stage {stage} file {filename}",
            )
    require(
        digest(EVIDENCE / "stage-1/event_dictionary.json")
        == baseline["event_dictionary_sha256"],
        "changed event definitions",
    )


def collect(label, kib, source, baseline):
    p = EVIDENCE / source
    r = read(p / "run.json")
    events = read(p / "events.json")
    totals = events["total"]
    geometry = events["geometry"]
    workload = r["workload"]
    require(
        r["status"] == "PASS"
        and r["output_bytes_compared"] == 1000
        and len((p / "output.bin").read_bytes()) == 1000
        and digest(p / "output.bin") == r["output_sha256"] == baseline["output_sha256"],
        source,
    )
    require(
        r["events_sha256"] == digest(p / "events.json")
        and r["simulator_sha256"] == r["expected_simulator_sha256"]
        and r["elf_sha256"] == workload["elf_sha256"],
        source,
    )
    require(
        int(r["metrics"]["cycles"]) == totals["cycles"]
        and int(r["metrics"]["instructions"])
        == totals["instructions"]
        == int(workload["expected_instructions"]),
        f"{source}: counters disagree",
    )
    require(
        geometry
        == {
            "i_ways": 4,
            "i_sets": 64,
            "i_line_bytes": 64,
            "d_ways": 4,
            "d_sets": 4 * kib,
            "d_line_bytes": 64,
            "ahb_bits": 64,
            "ram_bytes": 2**27,
            "ram_base": 0x80000000,
            "ram_latency": 0,
            "bpred": 1,
        },
        f"{source}: geometry differs",
    )
    if "custom_instructions" in workload:
        custom = {**read(p / "custom-metrics.json"), **read(p / "bank-metrics.json")}
        require(
            custom
            == workload["custom_instructions"]
            == r["metrics"]["custom_instructions"],
            source,
        )
    return {
        "program": label,
        "dcache_kib": kib,
        "delay_cycles_per_beat": 0,
        "cycles": totals["cycles"],
        "instructions": totals["instructions"],
        "d_cache_wait": totals["d_cache_wait"],
        "load_use": totals["load_use"],
        "operator_windows": len(events["units"]),
        "elf_sha256": r["elf_sha256"],
        "config_sha256": r["integration"]["config_sha256"],
        "simulator_sha256": r["simulator_sha256"],
        "events_sha256": r["events_sha256"],
        "units_sha256": r.get("profile_units_sha256", ""),
        "receipt": source + "/run.json",
    }


def main():
    baseline = read(OUTPUT / "baseline.json")
    check_historical_evidence(baseline)
    sources = [("B1", 16, "stage-1/receipts/B1")]
    sources.extend(
        ("original-2x4", kib, f"stage-2/receipts/X5-d{kib}k-w4-l64/runs")
        for kib in (4, 8, 16, 32, 64)
    )
    sources.extend(
        (label, 16, f"stage-4/full-rtl/{job}/runs")
        for label, job in (
            ("rebuilt-2x4", "baseline-a01"),
            ("global-4x2", "global-wsl-a01"),
            ("mixed", "mixed-wsl-a01"),
        )
    )
    rows = [collect(*source, baseline) for source in sources]
    original = next(
        r for r in rows if r["program"] == "original-2x4" and r["dcache_kib"] == 16
    )
    rebuilt = next(r for r in rows if r["program"] == "rebuilt-2x4")
    require(
        original["events_sha256"] == rebuilt["events_sha256"],
        "2x4 reference event mismatch",
    )
    with (OUTPUT / "baseline_controls.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
