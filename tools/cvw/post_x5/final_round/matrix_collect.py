"""Verify and publish the full frozen combined-policy cache sweep."""

import argparse
import csv
from decimal import Decimal
import json
from pathlib import Path
import re

from .collect import PAYLOAD, fetch
from .matrix_prepare import HIST, ORIGINAL, ROOT, SOURCE_REVISION, check_software
from .matrix_run import CAPACITIES, CAPTURE, ELF, INSTRUCTIONS, NOMINAL, ORACLE, REPEATS, WAITS, digest, name, read, require

# The legacy Stage 7 scripts use local imports. The existing collector sets their
# search path before these imports, as it does for the Stage 11 receipts.
from verify import verify_fixture_set, verify_run
from bridge_results import frozen_profile

OUT = HIST / "final-cache-matrix"
SOFTWARE = ORIGINAL / "software"
POINTS = {(cap, wait) for cap in CAPACITIES for wait in WAITS}
ARCHIVED = POINTS.difference(NOMINAL)
SCHEDULED_ELF = "74167b16afd184965b8ef7f1d1797078217f8e87ee57a01dfe250524caf70029"
SCHEDULED_CAPTURE = "b3d51862d158fbe4a4236f6d45c53a84b765e13bc226c6af3c77f699c3fdfe48"
WALLY = "712ee9719467e9e9987cebd55926ae8e01b08770"
COUNTERS = ("load_use", "store_load_interlock", "d_cache_wait", "ahb_read_beats", "ahb_write_beats")
REPRODUCTION = "python3 -m tools.cvw.post_x5.final_round.matrix_collect"


def csv_rows(path):
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream))


def index(rows, fields, expected):
    result = {}
    for row in rows:
        key = tuple(int(row[field]) for field in fields)
        require(key not in result, f"duplicate matrix cell: {key}")
        result[key] = row
    require(result.keys() == expected, f"incorrect matrix cells: missing {expected - result.keys()}, extra {result.keys() - expected}")
    return result


def family(capacity):
    return HIST / ("stage-7" if capacity == 16 else "stage-9")


def control_runs(capacity, wait):
    if capacity in (8, 32):
        return HIST / "stage-9/receipts" / name(capacity, wait) / "runs"
    require(capacity == 16, "unrecognized control capacity")
    bridge = HIST / "integration-5-8/latency-bridge"
    return bridge / (f"receipts/{name(capacity, wait)}/runs" if wait else "anchors/layer-k16/runs")


def combined_profile():
    contract, capture = check_software(SOFTWARE)
    spike = SOFTWARE / "spike"
    manifest = read(spike / "manifest.json")
    require(digest(spike / "manifest.json") == CAPTURE and
            manifest["input"]["sha256"] == capture["input_sha256"], "independent capture identity")
    for part in ("events.csv", "pcs.csv"):
        first, second = (f"run{i}.{part}" for i in (1, 2))
        require(digest(spike / first) == digest(spike / second)
                == manifest["files"][first]["sha256"] == manifest["files"][second]["sha256"], f"Spike repeat {part}")
    events = csv_rows(spike / "run1.events.csv")
    units = read(SOFTWARE / "units.json")
    workload = contract["X5"]
    regions = [(int(e["entry"]), int(e["return_pc"]), int(e["total"])) for e in events]
    require(len(events) == 65 and all(e["complete"] == "1" and e["status"] == e["faulted"] == "0" for e in events)
            and regions[0] == (int(workload["entry"], 16), int(workload["return"], 16), INSTRUCTIONS)
            and regions[1:] == [(u["entry"], u["return_pc"], u["instructions"]) for u in units], "independent Spike windows")
    return {"elf_sha256": ELF, "capture_id": CAPTURE, "input_sha256": capture["input_sha256"],
            "instructions": INSTRUCTIONS, "units": units, "custom_forms": capture["individual_custom_counts"],
            "linked_postincrement_sites": {"xldpi", "xsbpi"}}


def matched_area(capacity, proof, measurement):
    require(measurement["hardware_sha256"] == proof["hardware_sha256"]
            and measurement["configuration_sha256"] == proof["configuration_sha256"]
            and measurement["period_ns"] == proof["setup"]["clock"]["period_ns"] == 25
            and proof["dcache_kib"] == proof["geometry"]["capacity_kib"] == capacity
            and proof["geometry"]["sets"] == 4 * capacity
            and proof["geometry"]["ways"] == 4 and proof["geometry"]["line_bytes"] == 64
            and proof["wally_revision"] == WALLY and Decimal(measurement["area"]) > 0,
            f"mismatched qualified geometry or area: {capacity} KiB")
    return {**measurement, "status": "QUALIFIED", "geometry": proof["geometry"], "wally_revision": WALLY}


def qualified_areas():
    source = HIST / "stage-8/cache_synthesis.csv"
    qualified = {int(r["dcache_kib"]): r for r in csv_rows(source)
                 if r["hardware"] == "X4" and r["clock_ns"] == "25" and r["status"] == "PASS"}
    require(qualified.keys() == {8, 16}, "archived qualified 25 ns cohort")
    areas = {}
    for capacity, row in qualified.items():
        require(re.fullmatch(r"[a-f0-9]{64}", row["final_ddc_sha256"])
                and int(row["electrical_timing_violations"]) == 0 and int(row["sdc_commands"]) == 701
                and Decimal(row["slack_ns"]) >= 0 and Decimal(row["reloaded_slack_ns"]) >= 0,
                f"incomplete qualification: {capacity} KiB")
        areas[capacity] = {"hardware_sha256": row["hardware_sha256"], "area": row["area"],
                           "configuration_sha256": row["config_sha256"], "period_ns": 25,
                           "job_id": row["job_id"], "final_ddc_sha256": row["final_ddc_sha256"],
                           "source": str(source.relative_to(HIST)), "source_sha256": digest(source)}
    follow_up = HIST / "synthesis-follow-up.json"
    rows = [r for r in read(follow_up)["jobs"] if r["label"] == "X4-d32k-w4-l64-25ns"]
    require(len(rows) == 1, "32 KiB qualification receipt")
    row = rows[0]
    reload = row["independent_reload"]
    require(row["status"] == "QUALIFIED" and reload["status"] == "PASS" and row["job_id"] == reload["job_id"]
            and row["area"] == reload["area"] and row["slack_ns"] >= 0 and reload["slack_ns"] >= 0
            and row["constraint_violations"] == row["blackbox_count"] == row["exit_code"] == 0
            and reload["sdc_command_count"] == 701
            and reload["final_ddc_sha256"] == row["checkpoints"]["20-final"]["sha256"], "unqualified 32 KiB reload")
    areas[32] = {**{f: row[f] for f in ("hardware_sha256", "configuration_sha256", "period_ns", "job_id")},
                 "area": str(row["area"]), "final_ddc_sha256": reload["final_ddc_sha256"],
                 "source": str(follow_up.relative_to(HIST)), "source_sha256": digest(follow_up)}
    for capacity, measurement in areas.items():
        path = HIST / f"stage-8/inputs/X4-d{capacity}k-w4-l64.json"
        areas[capacity] = matched_area(capacity, read(path), measurement) | {
            "geometry_source": str(path.relative_to(HIST)), "geometry_source_sha256": digest(path)}
    return areas


def check_hardware(capacity, wait, area):
    source = family(capacity)
    path = source / f"hardware/X5-k{capacity}-l{wait}"
    config = path / "config.vh"
    zero = source / f"hardware/X5-k{capacity}-l0/config.vh"
    native = b"localparam RAM_LATENCY = 32'b0;"
    base = zero.read_bytes()
    expected = base.replace(native, f"localparam RAM_LATENCY = 32'd{wait};".encode()) if wait else base
    build = read(path / "build.json")
    integration = read(path / "integration.json")
    require(base.count(native) == 1 and config.read_bytes() == expected
            and digest(zero) == area["configuration_sha256"]
            and digest(config) == integration["config_sha256"]
            and digest(path / "integration.json") == build["integration_sha256"]
            and integration["wally_revision"] == WALLY and integration["stage7_configured_ram_latency"] == wait,
            f"unmatched RTL configuration or synthesis area: {capacity}/{wait}")
    directed = verify_fixture_set("X5", capacity, wait, evidence=source)
    require(len(directed) == 4, "missing directed proofs")
    return path, build, integration, source / f"fixtures/X5-k{capacity}-l{wait}/qualification.json"


def check_control(capacity, wait, published, profile, geometry):
    path = control_runs(capacity, wait)
    run = read(path / "run.json")
    events = read(path / "events.json")
    require(run["status"] == "PASS" and run["elf_sha256"] == profile["elf_sha256"] == SCHEDULED_ELF
            and run["workload"]["capture_id"] == profile["capture_id"] == SCHEDULED_CAPTURE
            and digest(path / "events.json") == run["events_sha256"] == published["events_sha256"]
            and len(events["units"]) == 64 and events["geometry"] == geometry
            and digest(path / "output.bin") == run["output_sha256"] == ORACLE
            and run["output_bytes_compared"] == 1000, f"wrong scheduled control: {capacity}/{wait}")
    if (capacity, wait) != (16, 0):
        proof, checked, _ = verify_run(path.parent, {"layer": profile}, evidence=family(capacity))
        if wait:
            require(proof["ram_wait_edges"] == wait * (checked["total"]["ahb_read_beats"] + checked["total"]["ahb_write_beats"]), "scheduled wait invariant")
    else:
        require(all(u["instructions"] == e["instructions"] for u, e in zip(profile["units"], events["units"], strict=True)), "scheduled zero anchor windows")
        require(run["metrics"]["custom_instructions"] == read(path / "custom-metrics.json") | read(path / "bank-metrics.json"), "scheduled zero anchor counts")
    total = events["total"]
    require(all(total[k] == int(published[k]) for k in ("cycles", "instructions", "d_cache_wait", "ahb_read_beats", "ahb_write_beats")), "scheduled CSV disagrees with receipt")
    return total, path


def check_attempt(path, capacity, wait, area, profile):
    for filename in ("contract.json", "capture.json", "units.json", "units.txt"):
        require(digest(path / "inputs" / filename) == digest(SOFTWARE / filename), f"unmatched combined {filename}")
    proof, events, _ = verify_run(path, {"layer": profile}, evidence=family(capacity), historical_zero=False)
    total = events["total"]
    geometry = area["geometry"]["elaborated"] | {"ram_latency": wait}
    observer = proof["ram_wait_edges"]
    require(proof["attempt"] == path.name and proof["capacity_kib"] == capacity and proof["delay"] == wait
            and proof["core"] == "X5" and proof["matched_units"] == 64 and proof["geometry"] == events["geometry"] == geometry
            and proof["output_sha256"] == ORACLE and proof["config_sha256"] == read(path / "runs/run.json")["integration"]["config_sha256"], "attempt, geometry or output mismatch")
    if wait:
        require(observer == wait * (total["ahb_read_beats"] + total["ahb_write_beats"]), "combined wait invariant")
    else:
        require(0 <= observer <= total["cycles"] and not proof["historical_complete_events_exact"], "zero-wait observer/control")
    return proof, total


def check_repeat(primary, repeated):
    checks = {}
    for file in PAYLOAD:
        first, second = (p / "runs" / file for p in (primary, repeated))
        require(first.read_bytes() == second.read_bytes(), f"repeat differs: {repeated.name}/{file}")
        checks[file] = digest(first)
    return checks


def write_csv(path, rows):
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")


def summarize(destination, *, partial=False):
    areas = qualified_areas()
    combined = combined_profile()
    scheduled = frozen_profile(HIST / "stage-6")
    control = [r for r in csv_rows(HIST / "stage-9/scheduled_cache_matrix.csv") if int(r["dcache_kib"]) in CAPACITIES]
    controls = index(control, ("dcache_kib", "added_wait_cycles"), POINTS)
    previous = index(csv_rows(ORIGINAL / "combined_cache_matrix.csv"), ("dcache_kib", "added_wait"), ARCHIVED)
    rows, checks, repeats, unavailable = [], {}, {}, []
    legacy = read(ROOT / "results/cvw/baseline/summary.json")["runs"]
    x5 = read(ROOT / "results/cvw/full-x5/summary.json")["runs"]["X5"]
    scope = "invocation M-stage entry commit inclusive to caller return-site commit exclusive"
    require(all(run["status"] == "PASS" and run["scope"] == scope
                for run in (legacy["B0"], legacy["B1"], x5)), "historical baseline or timed boundary")
    for capacity, wait in sorted(POINTS, key=lambda point: point[::-1]):
        area = areas[capacity]
        hw, build, _, fixture = check_hardware(capacity, wait, area)
        geometry = area["geometry"]["elaborated"] | {"ram_latency": wait}
        old, control_path = check_control(capacity, wait, controls[capacity, wait], scheduled, geometry)
        archived = (capacity, wait) in ARCHIVED
        root = ORIGINAL if archived else destination
        attempt = root / "full-rtl" / name(capacity, wait)
        if not (attempt / "validation.json").exists():
            unavailable.append(attempt.name)
            continue
        proof, new = check_attempt(attempt, capacity, wait, area, combined)
        if archived:
            prior = previous[capacity, wait]
            require(int(prior["final_cycles"]) == new["cycles"] and prior["events_sha256"] == proof["events_sha256"], "published combined anchor changed")
        if (capacity, wait) in (*REPEATS, (16, 0)):
            repetition = root / "full-rtl" / name(capacity, wait, "a02")
            if not (repetition / "validation.json").exists():
                unavailable.append(repetition.name)
            else:
                check_attempt(repetition, capacity, wait, area, combined)
                repeats[repetition.name] = {"status": "PASS", "primary": attempt.name, "payloads_sha256": check_repeat(attempt, repetition)}
        cycles = new["cycles"]
        saved = old["cycles"] - cycles
        cost = Decimal(area["area"])
        row = {"dcache_kib": capacity, "added_wait": wait, "attempt": attempt.name, "receipt_source": "archived" if archived else "new",
               "scheduled_cycles": old["cycles"], "final_cycles": cycles, "saved_cycles": saved,
               "cycle_reduction_percent": 100 * Decimal(saved) / old["cycles"], "cycle_speedup": Decimal(old["cycles"]) / cycles,
               "retired_instructions": new["instructions"], "cpi": Decimal(cycles) / new["instructions"]}
        for key in COUNTERS:
            row.update({f"scheduled_{key}": old[key], f"final_{key}": new[key], f"saved_{key}": old[key] - new[key]})
        row.update(events_sha256=proof["events_sha256"], scheduled_events_sha256=controls[capacity, wait]["events_sha256"],
                   ram_wait_edges=proof["ram_wait_edges"], area=cost, area_source=area["source"], area_job_id=area["job_id"],
                   area_qualification=area["status"], period_ns=25, seconds_at_25ns=Decimal("25e-9") * cycles,
                   throughput_per_area_at_25ns=Decimal(40000000) / (cycles * cost),
                   zero_wait_speedup_vs_b0=Decimal(legacy["B0"]["cycles"]) / cycles if not wait else "",
                   zero_wait_speedup_vs_b1=Decimal(legacy["B1"]["cycles"]) / cycles if not wait else "",
                   zero_wait_efficiency_vs_original_x5_16k=Decimal(x5["cycles"]) * Decimal(areas[16]["area"]) / (cycles * cost) if not wait else "")
        rows.append(row)
        checks[attempt.name] = {"status": "PASS", "validation_sha256": digest(attempt / "validation.json"),
                                "receipt": f"{'../final-9-12/' if archived else ''}full-rtl/{attempt.name}/validation.json",
                                "simulator_sha256": build["simulator_sha256"], "verilator": build["verilator"],
                                "configuration_sha256": digest(hw / "config.vh"),
                                "build": str((hw / "build.json").relative_to(HIST)), "build_sha256": digest(hw / "build.json"),
                                "directed_proof": str(fixture.relative_to(HIST)), "directed_proof_sha256": digest(fixture),
                                "control": str((control_path / "events.json").relative_to(HIST)),
                                "control_events_sha256": row["scheduled_events_sha256"], "checked_operator_windows": 64,
                                "checked_output_bytes": 1000, "custom_and_bank_counts_exact": True,
                                "wait_check": "exact per-beat equality" if wait else "zero-wait baseline observer"}
    require(partial or not unavailable, f"missing nominal or repeat evidence: {', '.join(unavailable)}")
    pareto = []
    for wait in WAITS:
        cohort = [row for row in rows if row["added_wait"] == wait]
        reference = next((r for r in cohort if r["dcache_kib"] == 16), None)
        for row in cohort:
            metric = row["throughput_per_area_at_25ns"]
            row["efficiency_vs_final_16k"] = metric / reference["throughput_per_area_at_25ns"] if reference else ""
            if len(cohort) != len(CAPACITIES):
                continue
            dominated = [other["dcache_kib"] for other in cohort
                         if other["final_cycles"] <= row["final_cycles"] and other["area"] <= row["area"]
                         and (other["final_cycles"] < row["final_cycles"] or other["area"] < row["area"])]
            pareto.append({"added_wait": wait, "dcache_kib": row["dcache_kib"], "final_cycles": row["final_cycles"],
                           "area": row["area"], "efficiency_vs_final_16k": row["efficiency_vs_final_16k"],
                           "nondominated": not dominated, "dominated_by_kib": " ".join(map(str, dominated)),
                           "lowest_cycles": row["final_cycles"] == min(r["final_cycles"] for r in cohort),
                           "highest_throughput_per_area": metric == max(r["throughput_per_area_at_25ns"] for r in cohort)})
    destination.mkdir(parents=True, exist_ok=True)
    write_csv(destination / "combined_cache_matrix.csv", rows)
    if pareto:
        write_csv(destination / "pareto.csv", pareto)
    write_json(destination / "area_join.json", areas)
    write_json(destination / "verification.json", {"cells": checks, "repeats": repeats, "unavailable": unavailable})
    write_json(destination / "manifest.json", {"status": "PARTIAL" if unavailable else "COMPLETE",
        "source_revision": SOURCE_REVISION, "elf_sha256": ELF, "capture_id": CAPTURE, "input_seed": 1,
        "output_sha256": ORACLE, "retired_instructions": INSTRUCTIONS, "nominal_cells": len(rows),
        "new_nominal_cells": len(rows) - len(ARCHIVED), "repeats_passed": len(repeats),
        "wally_revision": WALLY, "common_synthesis_period_ns": 25,
        "software": {str(p.relative_to(HIST)): digest(p) for p in (SOFTWARE / "contract.json", SOFTWARE / "rv64/build.json",
            SOFTWARE / "spike/manifest.json", HIST / "stage-10/selected_residual_policy.json", HIST / "stage-11/selection.json")},
        "external_inputs": "Original exact X5.elf and the retained Stage 7/9 WSL simulator overlays are required for new RTL executions.",
        "reproduction": REPRODUCTION})
    return rows


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fetch", nargs=2, metavar=("HOST", "PROJECT"))
    cli.add_argument("--attempt", action="append", help="Fetch only named completed attempts")
    cli.add_argument("--output", type=Path, default=OUT)
    cli.add_argument("--partial", action="store_true", help="Publish available qualified cells with missing attempts listed")
    args = cli.parse_args()
    allowed = [*(name(*p) for p in NOMINAL), *(name(*p, "a02") for p in REPEATS)]
    if args.fetch:
        names = args.attempt or allowed
        require(len(set(names)) == len(names) and all(n in allowed for n in names), "invalid/duplicate fetch attempts")
        fetch(*args.fetch, names, args.output)
    print(f"Verified {len(summarize(args.output, partial=args.partial))} nominal cells.")
