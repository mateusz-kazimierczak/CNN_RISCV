"""Collect and verify the scheduled X5 8/32 KiB sweep and matched cost joins."""

import argparse
import csv
import json
from pathlib import Path
import shutil
import sys

STAGE7 = Path(__file__).resolve().parents[1] / "stage7"
sys.path.insert(0, str(STAGE7))

from bridge_results import frozen_profile
from build import digest, read, require
from fetch import collect
from verify import HIST, verify_fixture_set, verify_run


OUT = HIST / "stage-9"
CAPACITIES = (8, 32)
WAITS = (0, 5, 10, 20)
REPEATS = ((8, 0), (8, 20))
RUN_FILES = ("events.json", "output.bin", "custom-metrics.json", "bank-metrics.json")


def case_name(capacity, wait, repeat=False):
    suffix = "a02" if repeat else "a01"
    return f"layer-k{capacity}-l{wait}-{suffix}"


def fetch(host, project):
    hardware = [f"X5-k{k}-l{wait}" for k in CAPACITIES for wait in WAITS]
    names = [case_name(k, wait) for k in CAPACITIES for wait in WAITS]
    names += [case_name(k, wait, repeat=True) for k, wait in REPEATS]
    collect(host, project, "hardware", hardware, OUT)
    collect(host, project, "runs", names, OUT)
    sources = OUT / "fixture_sources"
    sources.mkdir(exist_ok=True)
    for name in ("cache-cold.S", "cache-warm.S", "cache-independent.S"):
        shutil.copyfile(HIST / "stage-7/fixture_sources" / name, sources / name)
    for k in CAPACITIES:
        shutil.copyfile(HIST / f"stage-2/receipts/X5-d{k}k-w4-l64/fixture.S",
                        sources / f"eviction-k{k}.S")


def verified(capacity, wait, scheduled, repeat=False):
    name = case_name(capacity, wait, repeat)
    path = OUT / "receipts" / name
    row, events, _ = verify_run(path, {"layer": scheduled}, evidence=OUT)
    total = events["total"]
    require((row["capacity_kib"], row["delay"]) == (capacity, wait), name)
    if wait:
        require(row["ram_wait_edges"] == wait * (
            total["ahb_read_beats"] + total["ahb_write_beats"]), "wait edges")
    return total, path


def publish():
    scheduled = frozen_profile(HIST / "stage-6")
    qualified_fixtures = sum(
        len(verify_fixture_set("X5", k, wait, evidence=OUT))
        for k in CAPACITIES for wait in WAITS
    )
    prior_path = HIST / "integration-5-8/latency-bridge/scheduled_latency.csv"
    with prior_path.open() as source:
        anchors = {(int(r["dcache_kib"]), int(r["delay"])): r
                   for r in csv.DictReader(source)}
    with (HIST / "stage-5/joint_cache_tiling.csv").open() as source:
        frozen_cycles = {
            (int(row["capacity_kib"]), 0): int(row["cycles"])
            for row in csv.DictReader(source)
            if row["tile"] == "mixed" and row["status"] == "PASS"
        }
    for key, row in anchors.items():
        old = int(row["frozen_mixed_cycles_same_hardware_and_delay"])
        require(frozen_cycles.get(key, old) == old, "frozen mixed anchor disagrees")
        frozen_cycles[key] = old
    results = []
    with (HIST / "stage-8/cache_synthesis.csv").open() as source:
        cost_status = {
            int(row["dcache_kib"]): row
            for row in csv.DictReader(source)
            if row["hardware"] == "X4" and float(row["clock_ns"]) == 25
        }
    area = {
        kib: float(row["area"]) for kib, row in cost_status.items()
        if row["status"] == "PASS"
    }
    for capacity in (8, 16, 32, 64):
        for wait in WAITS:
            if capacity in CAPACITIES:
                total, path = verified(capacity, wait, scheduled)
                event_hash = digest(path / "runs/events.json")
                if (capacity, wait) in REPEATS:
                    _, repeat = verified(capacity, wait, scheduled, repeat=True)
                    require(all(digest(repeat / "runs" / f) == digest(path / "runs" / f)
                                for f in RUN_FILES), "repeat payload differs")
                source = str((path / "validation.json").relative_to(OUT))
            else:
                total = anchors[capacity, wait]
                require(total["elf_sha256"] == scheduled["elf_sha256"], "anchor ELF")
                event_hash = total["events_sha256"]
                source = "../" + str(prior_path.relative_to(HIST))
            cycles = int(total["cycles"])
            baseline_cycles = int(anchors[16, wait]["cycles"])
            cost = area.get(capacity)
            efficiency = baseline_cycles * area[16] / (cycles * cost) if cost else ""
            mixed = frozen_cycles.get((capacity, wait))
            results.append({
                "dcache_kib": capacity, "added_wait_cycles": wait, "cycles": cycles,
                "instructions": int(total["instructions"]), "events_sha256": event_hash,
                "frozen_mixed_cycles_same_hardware_and_wait": mixed if mixed else "",
                "cycles_saved_vs_frozen_mixed": mixed - cycles if mixed else "",
                "ahb_read_beats": int(total["ahb_read_beats"]),
                "ahb_write_beats": int(total["ahb_write_beats"]),
                "d_cache_wait": int(total["d_cache_wait"]),
                "matched_25ns_synthesis_status": cost_status[capacity]["status"],
                "qualified_area": cost if cost else "",
                "inferences_per_second_per_area_25ns": 40e6 / (cycles * cost) if cost else "",
                "throughput_per_area_vs_scheduled_16k": efficiency,
                "8k_break_even_cycles_at_equal_clock":
                    baseline_cycles * area[16] / area[8] if capacity == 8 else "",
                "source": source,
            })
    with (OUT / "scheduled_cache_matrix.csv").open("w", newline="") as dest:
        writer = csv.DictWriter(dest, fieldnames=list(results[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(results)
    (OUT / "scheduled_cache_manifest.json").write_text(json.dumps({
        "rtl_status": "PASS",
        "synthesis_status": "DEFERRED",
        "qualified_25ns_cost_geometries_kib": sorted(area),
        "new_nominal_cells": 8, "repeats": list(REPEATS),
        "verified_fixture_runs": qualified_fixtures, "elf_sha256": scheduled["elf_sha256"],
        "capture_id": scheduled["capture_id"], "total_nominal_cells": len(results),
    }, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", nargs=2, metavar=("HOST", "PROJECT"))
    args = parser.parse_args()
    if args.fetch:
        fetch(*args.fetch)
    publish()


if __name__ == "__main__":
    main()
