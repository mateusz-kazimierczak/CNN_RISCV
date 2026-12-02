"""WSL: validate a Stage 4 full inference against independent per-ELF evidence."""

import argparse
import json
import os
import platform
import subprocess
from pathlib import Path
import shutil
import sys
from types import SimpleNamespace


def read(path):
    return json.loads(path.read_text())


def require(value, reason):
    if not value:
        raise ValueError(reason)


def execute(project, variant, attempt, local_build=False):
    hardware = project / "hardware"
    sys.path.insert(0, str(hardware))
    from tools.cvw import run
    from tools.cvw.post_x5 import stage1

    reference = read(hardware / "reference/run.json")
    historical_digest = (
        "6c2ea9ea187a69ee2b56ff964b0f2214688c0f55c7cf2d1ab858dd0b1efb1c5a"
    )
    require(
        run.ROOT == hardware
        and reference["status"] == "PASS"
        and historical_digest
        == reference["expected_simulator_sha256"]
        == reference["simulator_sha256"],
        "wrong Stage 1 simulator",
    )
    require(
        run.digest(hardware / "reference/events.json")
        == reference["events_sha256"]
        == "12f082f22b51352a7241220f423f465846a4ae6856ae321404198ba5beb6bd2c",
        "incorrect baseline events",
    )
    sim_digest = historical_digest
    if local_build:
        simulator = (
            hardware
            / "overlay/sim/verilator/wkdir/arch_project_xdwmac8_testbench/Vtestbench"
        )
        sim_digest = run.digest(simulator)
        version = subprocess.check_output(
            [hardware / ".deps/verilator/bin/verilator", "--version"], text=True
        )
        require(
            version.startswith("Verilator 5.046 "), "unexpected local Verilator release"
        )
        os.environ["PATH"] = str(hardware / "bin") + os.pathsep + os.environ["PATH"]
        if variant != "2x4":
            baseline = read(project / "attempts/baseline-a01/validation.json")
            require(
                baseline["status"] == "PASS"
                and baseline["simulator_sha256"] == sim_digest
                and baseline["events_sha256"] == reference["events_sha256"],
                "local baseline identity check failed",
            )
    attempt.mkdir(parents=True, exist_ok=False)
    status = attempt / "status.json"
    record = dict(
        variant=variant,
        status="RUNNING",
        simulator_sha256=sim_digest,
        host_platform=platform.platform(),
        stage1_simulator_sha256=historical_digest,
        locally_rebuilt=local_build,
    )
    run.write_json(status, record)
    try:
        inputs = attempt / "inputs"
        shutil.copytree(project / "inputs" / variant, inputs)
        contract = inputs / "contract.json"
        audit = read(inputs / "capture.json")
        units = inputs / "units.txt"
        require(
            run.digest(units) == audit["unit_map_sha256"]
            and run.digest(inputs / "units.json") == audit["metadata_sha256"],
            "unit map changed",
        )
        require(
            read(contract)["X5"]["capture_id"] == audit["capture_id"],
            "capture identity differs",
        )
        overlay = attempt / "overlay"
        shutil.copytree(hardware / "overlay", overlay, symlinks=True)
        require(
            read(overlay / "integration.json") == reference["integration"],
            "hardware integration differs",
        )
        output = attempt / "runs"
        run.run(
            SimpleNamespace(
                configuration="X5",
                contract=contract,
                inputs=inputs,
                output=output,
                wally=overlay,
                jobs=2,
                timeout=14400,
                max_cycles=50000000000,
                expected_simulator_sha256=sim_digest,
                profile_events=True,
                profile_units=units,
            )
        )
        receipt = read(output / "run.json")
        events = read(output / "events.json")
        require(
            receipt["status"] == "PASS"
            and receipt["output_bytes_compared"] == 1000
            and events["geometry"] == stage1.GEOMETRY,
            "run gate failed",
        )
        stage1.check_events(events["total"])
        for expected, measured in zip(
            read(inputs / "units.json"), events["units"], strict=True
        ):
            require(
                expected["instructions"] == measured["instructions"],
                f"operator {expected['symbol']} retirement mismatch",
            )
            # A refill can start inside this operator and complete in its caller.
            # Only the full invocation must reconcile fill starts with bus completions.
            require(
                all(type(n) is int and 0 <= n < 2**64 for n in measured.values()),
                "invalid operator counter",
            )
            require(
                sum(measured[k] for k in stage1.PARTITION) == measured["cycles"]
                and measured["retire_busy"] == measured["instructions"],
                "operator cycle partition differs",
            )
            require(
                measured["ifu_lsu_overlap"]
                <= min(measured["ifu_wait"], measured["lsu_wait"])
                and measured["branch_mispredicts"]
                <= min(measured["branches"], measured["control_mispredicts"]),
                "operator overlap or branch count differs",
            )
        for key, value in events["total"].items():
            require(
                sum(row[key] for row in events["units"]) <= value,
                f"operator {key} sum exceeds full model",
            )
        if variant == "2x4":
            require(
                receipt["events_sha256"] == reference["events_sha256"],
                "baseline cannot reproduce complete Stage 1 event stream",
            )
        record.update(
            status="PASS",
            metrics=receipt["metrics"],
            events_sha256=receipt["events_sha256"],
        )
    except Exception as exc:
        record.update(status="FAIL", error=str(exc))
        raise
    finally:
        run.write_json(status, record)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("variant")
    parser.add_argument("attempt")
    parser.add_argument(
        "--local-build",
        action="store_true",
        help="use explicitly matched macOS rebuild",
    )
    args = parser.parse_args()
    execute(
        args.project.resolve(),
        args.variant,
        args.project.resolve() / "attempts" / args.attempt,
        args.local_build,
    )
