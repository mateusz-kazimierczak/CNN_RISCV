"""Freeze replay winners, validate distinct layer policies and independently repeat the full winner."""

import argparse
from pathlib import Path
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

from study import ROOT
from evidence import RESULTS, WORK, digest, read, require, write
from full import collect, validate


def invoke(name, *args):
    log = WORK / (name + ".log")
    with log.open("x") as stream:
        subprocess.run(
            list(map(str, args)),
            cwd=ROOT,
            stdout=stream,
            stderr=subprocess.STDOUT,
            check=True,
        )


def study(name, *args):
    invoke(name, sys.executable, Path(__file__).with_name("study.py"), *args)


def layer_build(policy):
    output = WORK / "layer-policy.json"
    write(output, policy)
    study("generate-layer-a01", "generate", "layer", "--policy", output)
    for kind in ("native", "capture", "sanitized"):
        for command in ("build", "compare"):
            invoke(
                f"layer-{kind}-{command}-a01",
                sys.executable,
                "tools/build_a0.py",
                command,
                "--kind",
                kind,
                "--generated-dir",
                WORK / "layer",
            )
    study("verify-layer-a01", "verify", "layer")
    invoke(
        "export-layer-a01",
        sys.executable,
        Path(__file__).with_name("full.py"),
        "export",
        "layer",
    )


def measure(label, attempt):
    invoke(
        attempt + "-launcher",
        sys.executable,
        Path(__file__).with_name("full.py"),
        "measure",
        label,
        attempt,
    )
    return validate(attempt, label)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--resume-measured", action="store_true")
    a = p.parse_args()
    checksum = RESULTS / "replay_selection.json"
    if not checksum.exists():
        invoke(
            "all-node-selection",
            sys.executable,
            Path(__file__).with_name("evidence.py"),
            "S0",
            "S1",
            "S2",
            "S3",
            "S4",
            "--freeze",
        )
    frozen = read(checksum)
    global_best = frozen["best_global"]
    policy = frozen["policy"]
    require(
        global_best != "S0",
        "no global cycle winner: retain S0 or validate a distinct layer winner",
    )
    same = all(s == global_best for s in policy.values()) and len(policy) == 32
    labels = [global_best] if same else [global_best, "layer"]
    with ThreadPoolExecutor(max_workers=2) as ex:
        queue = {}
        for label in labels:
            attempt = f"{label}-a01"
            if (
                a.resume_measured
                and (WORK / "full/attempts" / attempt / "validation.json").exists()
            ):
                queue[label] = ex.submit(validate, attempt, label)
                continue
            if label == "layer" and not (
                a.resume_measured and (WORK / "full/inputs/layer").exists()
            ):
                layer_build(policy)
            queue[label] = ex.submit(measure, label, attempt)
        measured = {label: future.result() for label, future in queue.items()}
    winner = min(measured, key=lambda label: measured[label]["cycles"])
    require(
        measured[winner]["cycles"] < 228185786,
        "full candidate did not improve frozen baseline",
    )
    repeat = f"{winner}-repeat-a01"
    if (
        a.resume_measured
        and (WORK / "full/attempts" / repeat / "validation.json").exists()
    ):
        validate(repeat, winner)
    else:
        measure(winner, repeat)
    collect(
        [
            "S0=mixed-s0-a01",
            *[f"{label}={label}-a01" for label in labels],
            f"{winner}={repeat}",
        ]
    )
    chosen = read(WORK / "full/inputs" / winner / "contract.json")
    elf = read(RESULTS / "software" / winner / "elf-identity.json")
    from study import NODES, TILES

    record = dict(
        status="PASS",
        reference="S0",
        reference_cycles=228185786,
        hardware="X5, 16 KiB D-cache",
        choice=winner,
        cycles=measured[winner]["cycles"],
        schedules_by_node={
            str(n): policy.get(str(n), "S0") if winner == "layer" else winner
            for n in NODES
        },
        tiles_by_node={str(n): TILES.get(n, "2x4") for n in NODES},
        hardware_changed=False,
        candidates={s: measured[s]["cycles"] for s in labels},
        checkpoint=chosen["X5"],
        reference_checkpoint=read(WORK / "full/inputs/mixed/contract.json")["X5"],
        full_events_sha256=measured[winner]["events_sha256"],
        repeat_attempt=repeat,
        simulator_sha256=measured[winner]["simulator_sha256"],
        elf_identity=elf,
        pre_full_selection_sha256=digest(checksum),
        canonical_output_sha256=chosen["expected_output_sha256"],
        bridge_export=str(WORK / "full/inputs" / winner),
        bridge_files={
            f.name: digest(f)
            for f in sorted((WORK / "full/inputs" / winner).iterdir())
            if f.is_file()
        },
        production_default="2x4; unchanged",
        integration_status="independent cohort; new geometries require matched bridge",
    )
    write(RESULTS / "schedule_selection.json", record)


if __name__ == "__main__":
    main()
