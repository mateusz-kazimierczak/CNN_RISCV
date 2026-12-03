"""Verify the final combined timed runs and match them to the qualified areas."""

import argparse
import csv
from pathlib import Path

from tools.cvw.post_x5.stage11.measurements import (
    INPUTS, POINTS, RUN, archive, case, verify,
)
from tools.cvw.post_x5.stage11.screen import HIST, ROOT, replay

OUT = HIST / "final-9-12"
WORK = ROOT / "build/experiments/post-x5/final"
REPEAT = "layer-k16-l0-a02"
PAYLOAD = ("events.json", "output.bin", "custom-metrics.json", "bank-metrics.json")


def fetch(host, project, names, destination=OUT):
    paths = {}
    for name in names:
        for suffix in ("status.json", "validation.json", *("runs/" + f for f in RUN),
                       *("inputs/" + f for f in INPUTS)):
            paths[f"attempts/{name}/{suffix}"] = destination / "full-rtl" / name / suffix
    with archive(host, project, list(paths)) as tar:
        members = tar.getmembers()
        replay.require(sorted(m.name for m in members) == sorted(paths), "missing final receipts")
        for member in members:
            replay.require(member.isfile(), "unexpected final receipt type")
            path = paths[member.name]
            path.parent.mkdir(parents=True, exist_ok=True)
            content = tar.extractfile(member).read()
            if path.exists():
                replay.require(path.read_bytes() == content, "changed final evidence")
            else:
                path.write_bytes(content)


def verified_rows(software, destination=OUT):
    root = destination / "full-rtl"
    area = {}
    with (HIST / "stage-8/cache_synthesis.csv").open() as file:
        for row in csv.DictReader(file):
            if row["hardware"] == "X4" and row["clock_ns"] == "25" and row["status"] == "PASS":
                area[int(row["dcache_kib"])] = float(row["area"])
    rows = []
    for capacity, delay in POINTS:
        path = root / case(capacity, delay)
        old, new = verify(capacity, delay, path, software)
        rows.append({
            "dcache_kib": capacity, "added_wait": delay,
            "reference_scheduled_cycles": old["cycles"], "final_cycles": new["cycles"],
            "saved_cycles": old["cycles"] - new["cycles"],
            "retired_instructions": new["instructions"],
            "load_use": new["load_use"], "store_load_interlock": new["store_load_interlock"],
            "d_cache_wait": new["d_cache_wait"], "ahb_read_beats": new["ahb_read_beats"],
            "ahb_write_beats": new["ahb_write_beats"], "area": area[capacity],
            "inferences_per_second_per_area_at_25ns": 40e6 / (area[capacity] * new["cycles"]),
            "events_sha256": replay.digest(path / "runs/events.json"),
        })
    for row in rows:
        anchor = next(r for r in rows if r["dcache_kib"] == 16
                      and r["added_wait"] == row["added_wait"])
        field = "inferences_per_second_per_area_at_25ns"
        row["efficiency_vs_final_16k"] = row[field] / anchor[field]
    repeat = root / REPEAT
    verify(16, 0, repeat, software)
    primary = root / case(16, 0)
    replay.require(all(replay.digest(primary / "runs" / f)
                       == replay.digest(repeat / "runs" / f) for f in PAYLOAD),
                   "final 16 KiB repeat differs")
    return rows


def write_table(rows, software, destination=OUT):
    with (destination / "combined_cache_matrix.csv").open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    data = replay.read(software / "contract.json")["X5"]
    replay.write(destination / "combined_manifest.json", {
        "status": "PASS", "nominal_cells": len(rows),
        "repeated_cell": {"dcache_kib": 16, "added_wait": 0, "attempt": REPEAT},
        "elf_sha256": data["elf_sha256"], "capture_id": data["capture_id"],
        "nominated_policies": {"residual": "../stage-10/selected_residual_policy.json",
                               "macro": "../stage-11/selection.json"},
        "qualified_synthesis": "../stage-8/cache_synthesis.csv",
        "synthesis_this_round": "DEFERRED",
    })


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", nargs=2, metavar=("HOST", "PROJECT"))
    parser.add_argument("--software", type=Path, default=OUT / "software")
    parser.add_argument("--output", type=Path, default=OUT)
    args = parser.parse_args()
    if args.fetch:
        fetch(*args.fetch, [*(case(*p) for p in POINTS), REPEAT], args.output)
    write_table(verified_rows(args.software, args.output), args.software, args.output)
