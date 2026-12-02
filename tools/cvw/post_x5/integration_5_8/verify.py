"""Verify the published stage inventories and joint performance/area evidence."""

import csv
import json
import math

from .baselines import (
    EVIDENCE,
    OUTPUT,
    ROOT,
    check_historical_evidence,
    digest,
    read,
    require,
)
from .comparisons import receipt


def inventory(directory):
    index = directory / "SHA256SUMS"
    records = index.read_text().splitlines()
    names = set()
    for row in records:
        expected, name = row.split("  ", 1)
        require(
            name not in names and digest(directory / name) == expected,
            str(directory / name),
        )
        names.add(name)
    return {"sha256": digest(index), "verified_files": len(names)}


def verify_cost(baseline):
    with (EVIDENCE / "stage-8/cache_synthesis.csv").open() as source:
        geometries = {
            (r["hardware"], int(r["dcache_kib"])): r
            for r in csv.DictReader(source)
            if r["status"] == "PASS" and float(r["clock_ns"]) == 25
        }
    with (EVIDENCE / "stage-8/performance_area.csv").open() as source:
        rows = list(csv.DictReader(source))
    base_area = float(geometries["X4", 16]["area"])
    base_cycles = int(
        next(
            r["cycles"]
            for r in rows
            if r["policy"] == "2x4" and int(r["dcache_kib"]) == 16
        )
    )
    for row in rows:
        key = row["hardware"], int(row["dcache_kib"])
        src = "results/experiments/post-x5/" + row["rtl_receipt"]
        require(digest(ROOT / src) == row["rtl_receipt_sha256"], src)
        run, events = receipt(src, baseline)
        require(
            run["elf_sha256"] == row["elf_sha256"]
            and int(row["cycles"]) == events["total"]["cycles"]
            and events["geometry"]["ram_latency"] == 0,
            src,
        )
        if key not in geometries:
            require(
                not row["area"] and not row["throughput_per_area_vs_X5"],
                "unqualified geometry acquired cost",
            )
            continue
        hw = geometries[key]
        require(
            float(row["area"]) == float(hw["area"])
            and row["hardware_sha256"] == hw["hardware_sha256"]
            and row["synthesis_job"] == hw["job_id"],
            "hardware cost join",
        )
        calculated = base_cycles / int(row["cycles"]) * base_area / float(hw["area"])
        require(
            math.isclose(
                calculated, float(row["throughput_per_area_vs_X5"]), rel_tol=1e-12
            ),
            "throughput per area",
        )
    feasible = [r for r in rows if r["area"]]
    for r in feasible:
        dominated = any(
            int(q["cycles"]) <= int(r["cycles"])
            and float(q["area"]) <= float(r["area"])
            and (
                int(q["cycles"]) < int(r["cycles"])
                or float(q["area"]) < float(r["area"])
            )
            for q in feasible
        )
        require(
            (r["pareto_among_qualified"].lower() == "true") == (not dominated),
            "Pareto membership",
        )
    return {
        "costed_rows": len(feasible),
        "total_rows": len(rows),
        "qualified_geometries": len(geometries),
    }


def main():
    baseline = read(OUTPUT / "baseline.json")
    check_historical_evidence(baseline)
    stages = {str(n): inventory(EVIDENCE / f"stage-{n}") for n in (5, 6, 7, 8)}
    selected = read(EVIDENCE / "stage-6/schedule_selection.json")
    best = read(EVIDENCE / "stage-5/selection.json")["fastest"]
    stock = read(OUTPUT / "reviews/stock-zero-repeat.json")
    delayed = read(OUTPUT / "latency-bridge/bridge_manifest.json")
    require(
        best["tile"] == "mixed"
        and stock["status"] == delayed["status"] == selected["status"] == "PASS",
        "bridge gates",
    )
    require(
        stock["events_sha256"] == stock["repeat_events_sha256"]
        and delayed["elf_sha256"] == selected["bridge_files"]["X5.elf"],
        "bridge repeat or software identity",
    )
    require(
        delayed["matched_cells"] == delayed["expected_cells"] == 8
        and delayed["matched_unit_windows"] == 512,
        "latency coverage",
    )
    info = {
        "baseline_revision": baseline["revision"],
        "stage_inventories": stages,
        "zero_delay_cycles": stock["cycles"],
        "zero_delay_events_sha256": stock["events_sha256"],
        "scheduled_elf_sha256": delayed["elf_sha256"],
        "scheduled_capture_id": delayed["capture_id"],
        "geometry_kib": best["capacity_kib"],
        "qualified_latency_cells": delayed["matched_cells"],
        "area_join": verify_cost(baseline),
    }
    (OUTPUT / "contract_manifest.json").write_text(json.dumps(info, indent=2) + "\n")


if __name__ == "__main__":
    main()
