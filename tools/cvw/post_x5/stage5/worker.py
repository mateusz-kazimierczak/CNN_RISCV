"""Run a frozen Stage 4 software contract on a verified Stage 2 capacity overlay."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from types import SimpleNamespace

ORACLE = "6df1afb3691f347c05e8e671989c0c2121a6a295ec52a38b11c1422db03e070e"
SEED = "656c4935ee43649bf2d57b7b82e4394ea1c9a528b6c0c63148b8c787362d976b"
CONTROL = {"mixed": "mixed-wsl-a01", "4x2": "global-wsl-a01", "2x4": "baseline-a01"}


def read(path):
    return json.loads(path.read_text())


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def simulator(overlay):
    config = read(overlay / "integration.json")["configuration"]
    return overlay / "sim/verilator/wkdir" / (config + "_testbench") / "Vtestbench"


def preflight(project, kib):
    from tools.cvw import run
    from tools.cvw.post_x5 import stage2

    overlay = project / "overlays" / str(kib)
    geometry = stage2.Geometry(kib, 4, 64)
    prior = project / "refs/stage-2/receipts" / ("X5-" + geometry.label)
    receipt = read(prior / "runs/run.json")
    integration = read(overlay / "integration.json")
    check(integration == receipt["integration"], "original Stage 2 overlay differs")
    check(receipt["status"] == "PASS" and run.digest(simulator(overlay)) ==
          receipt["expected_simulator_sha256"] == receipt["simulator_sha256"], "simulator changed")
    base = project / "refs/stage-4/full-rtl/mixed-wsl-a01/runs/run.json"
    other = read(base)["integration"]
    config = "config/" + integration["configuration"] + "/config.vh"
    expected_sources = dict(other["files_sha256"])
    expected_sources[config] = integration["config_sha256"]
    check(expected_sources == integration["files_sha256"], "unmatched non-cache source")
    default = (project / "overlays/16" / config).read_text()
    check((overlay / config).read_text() == stage2.rewrite_config(default, geometry), "capacity edit differs")
    check(integration["stage2_geometry"] == geometry.describe(), "geometry contract")
    folder = project / "fixtures" / str(kib)
    result = stage2.fixture("X5", geometry, overlay, folder)
    from profile_spike import Elf
    original = project / "fixture-elf" / (str(kib) + ".elf")
    old = read(prior / "fixtures/verification.json")
    fresh = read(folder / "verification.json")
    a, b = Elf(original), Elf(folder / "smoke.elf")
    check(run.digest(original) == old["elf_sha256"] and fresh["elf_sha256"] == run.digest(b.path)
          and a.allocated() == b.allocated() and a.loads == b.loads, "fixture load image differs")
    check(fresh["cases"] == old["cases"] and run.digest(folder / "events.json") ==
          run.digest(prior / "fixtures/events.json"), "Stage 2 fixture changed")
    check(run.digest(simulator(overlay)) == receipt["simulator_sha256"], "fixture rebuilt simulator")
    run.write_json(folder / "accepted.json", result | dict(fixture_loaded_image_equal=True, geometry=geometry.describe(),
                   simulator_sha256=receipt["simulator_sha256"], config_sha256=integration["config_sha256"]))


def measure(project, kib, tile, attempt, repeat=None):
    from tools.cvw import run
    from tools.cvw.post_x5 import stage1, stage2

    output = project / "attempts" / attempt
    output.mkdir()
    row = dict(status="RUNNING", kib=kib, tile=tile, attempt=attempt)
    run.write_json(output / "status.json", row)
    try:
        source = project / "inputs" / tile
        ref = project / "refs/stage-4/full-rtl" / CONTROL[tile]
        reference = read(ref / "runs/run.json")
        for name in ("contract.json", "units.txt", "units.json", "capture.json"):
            check(run.digest(source / name) == run.digest(ref / "inputs" / name), "export metadata: " + name)
        contract = read(source / "contract.json")
        capture = read(source / "capture.json")
        workload = contract["X5"]
        check(run.digest(source / "X5.elf") == workload["elf_sha256"] == reference["elf_sha256"] and
              workload == reference["workload"] and capture["capture_id"] == workload["capture_id"] and
              capture["input_sha256"] == SEED and reference["status"] == "PASS" and
              contract["expected_output_sha256"] == run.digest(source / "expected-output.bin") == ORACLE,
              "frozen ELF, Spike capture or oracle changed")
        fixture = read(project / "fixtures" / str(kib) / "accepted.json")
        geometry = stage2.Geometry(kib, 4, 64)
        check(fixture["status"] == "PASS" and fixture["geometry"] == geometry.describe(), "fixture failed")
        # wsim writes to its overlay and ELF directory. Give each attempt separate copies.
        overlay = output / "overlay"
        shutil.copytree(project / "overlays" / str(kib), overlay, symlinks=True)
        inputs = output / "inputs"
        shutil.copytree(source, inputs)
        runs = output / "runs"
        run.run(SimpleNamespace(configuration="X5", contract=inputs / "contract.json", inputs=inputs,
                output=runs, wally=overlay, jobs=4, timeout=14400, max_cycles=3000000000,
                expected_simulator_sha256=fixture["simulator_sha256"], profile_events=True,
                profile_units=inputs / "units.txt"))
        r = read(runs / "run.json")
        events = read(runs / "events.json")
        check(r["status"] == "PASS" and r["output_bytes_compared"] == 1000 and
              run.digest(runs / "output.bin") == r["output_sha256"] == ORACLE and
              r["profile_units_sha256"] == capture["unit_map_sha256"] and
              events["geometry"] == geometry.elaborated and
              r["metrics"]["scope"] == reference["metrics"]["scope"], "measurement scope or oracle")
        check(read(runs / "custom-metrics.json") | read(runs / "bank-metrics.json") ==
              workload["custom_instructions"] == r["metrics"]["custom_instructions"], "retirement forms")
        check(read(ref / "validation.json")["verified_custom_counts"] == capture["individual_custom_counts"],
              "frozen linked opcode proof differs")
        units = read(inputs / "units.json")
        total = events["total"]
        stage1.check_events(total)
        check(len(units) == len(events["units"]) == 64 and total["instructions"] == int(workload["expected_instructions"]),
              "wrong unit count or retirements")
        for unit, counts in zip(units, events["units"]):
            check(unit["instructions"] == counts["instructions"] and counts["instructions"] == counts["retire_busy"]
                  and sum(counts[col] for col in stage1.PARTITION) == counts["cycles"] and
                  all(type(n) is int and 0 <= n < 2**64 for n in counts.values()), "unit mismatch")
        check(all(sum(counts[key] for counts in events["units"]) <= n for key, n in total.items()), "overlapping units")
        digest = run.digest(runs / "events.json")
        check(r["events_sha256"] == digest, "event digest changed")
        if kib == 16:
            check(reference["events_sha256"] == digest, "16 KiB did not reproduce all frozen counters")
        if repeat:
            check(read(project / "attempts" / repeat / "status.json")["events_sha256"] == digest,
                  "repeat differed")
        row.update(status="PASS", events_sha256=digest, cycles=total["cycles"], instructions=total["instructions"],
                   config_sha256=fixture["config_sha256"], simulator_sha256=r["simulator_sha256"],
                   contract_sha256=r["contract_sha256"], elf_sha256=r["elf_sha256"], repeat_of=repeat)
    except Exception as exc:
        row.update(status="FAIL", reason=str(exc))
        raise
    finally:
        run.write_json(output / "status.json", row)
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("operation", choices=("matrix", "fixture", "measure"))
    parser.add_argument("--kib", type=int, choices=(4, 8, 16, 32, 64))
    parser.add_argument("--tile", choices=CONTROL)
    parser.add_argument("--attempt")
    parser.add_argument("--repeat")
    args = parser.parse_args()
    project = args.project.resolve()
    hardware = project / "hardware"
    os.chdir(hardware)
    sys.path.insert(0, str(hardware))
    if args.operation == "fixture":
        return preflight(project, args.kib)
    if args.operation == "measure":
        return measure(project, args.kib, args.tile, args.attempt, args.repeat)
    preflight(project, 16)
    with ThreadPoolExecutor(max_workers=2) as pool:
        anchor = pool.submit(measure, project, 16, "mixed", "mixed-16-a01")
        for kib in (64, 8, 32):
            preflight(project, kib)
        anchor.result()
        jobs = [pool.submit(measure, project, kib, tile, f"{tile}-{kib}-a01")
                for kib in (64, 8, 32) for tile in ("mixed", "4x2")]
        results = sorted((job.result() for job in jobs), key=lambda r: r["cycles"])
        best = results[0]
        # Predeclare <=0.5% as a near tie. Repeat the fastest and every near-tied runner-up.
        repeats = [pool.submit(measure, project, r["kib"], r["tile"], r["attempt"].replace("a01", "repeat-a01"),
                               r["attempt"]) for r in results if r["cycles"] <= best["cycles"] * 1.005]
        for job in repeats:
            job.result()


if __name__ == "__main__":
    main()
