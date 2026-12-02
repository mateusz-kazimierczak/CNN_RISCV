"""WSL runner for a frozen scheduled ELF on a fresh copy of the Stage 5 hardware."""

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path
from types import SimpleNamespace


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check(test, why):
    if not test:
        raise ValueError(why)


def execute(args):
    project = args.stage5.resolve()
    sys.path.insert(0, str(project / "hardware"))
    from tools.cvw import run
    from tools.cvw.post_x5 import stage1

    check(run.ROOT == project / "hardware", "incorrect hardware runner")
    control = read(args.geometry_run / "run.json")
    config = control["integration"]["configuration"]
    geometry = read(args.geometry_run / "events.json")["geometry"]
    fixture = read(project / "fixtures" / str(args.kib) / "accepted.json")
    check(
        control["status"] == fixture["status"] == "PASS"
        and control["simulator_sha256"]
        == control["expected_simulator_sha256"]
        == fixture["simulator_sha256"],
        "hardware gate",
    )
    check(
        control["events_sha256"] == sha(args.geometry_run / "events.json")
        and control["integration"]["config_sha256"] == fixture["config_sha256"]
        and geometry["ram_latency"] == 0
        and geometry["d_sets"] == 4 * args.kib,
        "geometry proof",
    )
    source = project / "overlays" / str(args.kib)
    sim = source / "sim/verilator/wkdir" / (config + "_testbench") / "Vtestbench"
    check(
        read(source / "integration.json") == control["integration"]
        and sha(sim) == control["simulator_sha256"],
        "Stage 5 hardware changed",
    )
    contract = read(args.export / "contract.json")
    capture = read(args.export / "capture.json")
    software = read(args.software_run)
    w = contract["X5"]
    check(
        software["status"] == "PASS"
        and w == software["workload"]
        and software["elf_sha256"]
        == w["elf_sha256"]
        == args.elf_sha256
        == sha(args.export / "X5.elf")
        and w["capture_id"] == capture["capture_id"]
        and software["contract_sha256"] == sha(args.export / "contract.json"),
        "scheduled ELF or Spike identity differs",
    )
    check(
        software["profile_units_sha256"]
        == capture["unit_map_sha256"]
        == sha(args.export / "units.txt")
        and sha(args.export / "units.json") == capture["metadata_sha256"]
        and capture["input_sha256"]
        == "656c4935ee43649bf2d57b7b82e4394ea1c9a528b6c0c63148b8c787362d976b",
        "unit or input identity",
    )
    check(
        software["output_sha256"]
        == control["output_sha256"]
        == sha(args.export / "expected-output.bin")
        == "6df1afb3691f347c05e8e671989c0c2121a6a295ec52a38b11c1422db03e070e",
        "oracle",
    )
    attempt = args.attempt.resolve()
    attempt.mkdir(parents=True, exist_ok=False)
    status = {
        "status": "RUNNING",
        "scheduled_run_sha256": sha(args.software_run),
        "geometry_run_sha256": sha(args.geometry_run / "run.json"),
        "elf_sha256": args.elf_sha256,
    }
    run.write_json(attempt / "status.json", status)
    try:
        inputs = attempt / "inputs"
        shutil.copytree(args.export, inputs)
        overlay = attempt / "overlay"
        shutil.copytree(source, overlay, symlinks=True)
        runs = attempt / "runs"
        run.run(
            SimpleNamespace(
                configuration="X5",
                contract=inputs / "contract.json",
                inputs=inputs,
                output=runs,
                wally=overlay,
                jobs=2,
                timeout=14400,
                max_cycles=3000000000,
                expected_simulator_sha256=control["simulator_sha256"],
                profile_events=True,
                profile_units=inputs / "units.txt",
            )
        )
        result = read(runs / "run.json")
        events = read(runs / "events.json")
        units = read(inputs / "units.json")
        stage1.check_events(events["total"])
        check(
            result["status"] == "PASS"
            and result["integration"] == control["integration"]
            and result["metrics"]["scope"] == software["metrics"]["scope"]
            and result["metrics"]["custom_instructions"] == w["custom_instructions"]
            and result["metrics"]["instructions"] == w["expected_instructions"]
            and events["total"]["instructions"] == int(w["expected_instructions"]),
            "hardware, scope or counters",
        )
        check(
            events["geometry"] == geometry
            and len(events["units"]) == len(units) == 64
            and all(
                e["instructions"] == u["instructions"]
                for e, u in zip(events["units"], units, strict=True)
            ),
            "unit counts or elaborated geometry",
        )
        check(
            result["output_bytes_compared"] == 1000
            and (runs / "output.bin").read_bytes()
            == (inputs / "expected-output.bin").read_bytes(),
            "output bytes",
        )
        check(result["events_sha256"] == sha(runs / "events.json"), "event hash")
        if args.repeat_of:
            first = read(args.repeat_of / "validation.json")
            check(
                first["status"] == "PASS"
                and first["elf_sha256"] == args.elf_sha256
                and first["events_sha256"] == result["events_sha256"],
                "independent repeat differs",
            )
        status.update(
            status="PASS",
            cycles=events["total"]["cycles"],
            instructions=events["total"]["instructions"],
            events_sha256=result["events_sha256"],
            simulator_sha256=result["simulator_sha256"],
            config_sha256=result["integration"]["config_sha256"],
            capture_id=capture["capture_id"],
            script_sha256=sha(Path(__file__)),
        )
        run.write_json(attempt / "validation.json", status)
    except Exception as exc:
        status.update(status="FAIL", error=str(exc))
        raise
    finally:
        run.write_json(attempt / "status.json", status)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("stage5", "geometry-run", "export", "software-run", "attempt"):
        parser.add_argument("--" + field, type=Path, required=True)
    parser.add_argument("--kib", type=int, choices=(8, 16, 32, 64), required=True)
    parser.add_argument("--elf-sha256", required=True)
    parser.add_argument("--repeat-of", type=Path)
    execute(parser.parse_args())
