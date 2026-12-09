"""Run the eight new cache cells and their endpoint repeats in a private WSL project."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import fcntl
import hashlib
import json
from pathlib import Path
import subprocess
import sys

NOMINAL = ((32, 0), (32, 20), (8, 5), (16, 5), (32, 5), (8, 10), (16, 10), (32, 10))
REPEATS = ((32, 0), (32, 20))
CAPACITIES = (8, 16, 32)
WAITS = (0, 5, 10, 20)
ELF = "6b23041942380b9bd23f5b8f8150048a6ecc18256d01e81ae9ed5bb1ade1bb23"
CAPTURE = "59800125c8d27e38e98a560e744dbeb6cb8a84e8d0b42eeca4a7dcde1508fae9"
ORACLE = "6df1afb3691f347c05e8e671989c0c2121a6a295ec52a38b11c1422db03e070e"
INSTRUCTIONS = 159899002


def name(capacity, delay, attempt="a01"):
    return f"layer-k{capacity}-l{delay}-{attempt}"


def digest(path):
    sha = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            sha.update(block)
    return sha.hexdigest()


def read(path):
    return json.loads(path.read_text())


def require(condition, message):
    if not condition:
        raise ValueError(message)


def preflight(project, seven, nine):
    accepted = read(project / "runner/accepted.json")
    export = project / "exports/combined"
    for file, sha in accepted["export"].items():
        require(digest(export / file) == sha, f"combined export changed: {file}")
    contract = read(export / "contract.json")
    require(digest(export / "X5.elf") == contract["X5"]["elf_sha256"] == ELF
            and read(export / "capture.json")["capture_id"] == contract["X5"]["capture_id"] == CAPTURE
            and int(contract["X5"]["expected_instructions"]) == INSTRUCTIONS
            and digest(export / "expected-output.bin") == ORACLE, "unmatched combined export")
    for file in ("full.py", "build.py", "matrix_run.py"):
        require(digest(project / "runner" / file) == accepted["runner"][file], f"runner changed: {file}")
    for capacity in CAPACITIES:
        qualified = seven if capacity == 16 else nine
        anchor = qualified / "attempts/mixed-k16-l0-a01/validation.json"
        proof = read(anchor)
        require(proof["status"] == "PASS" and proof["historical_complete_events_exact"]
                and proof["events_sha256"] == accepted["zero_baseline_events_sha256"], "zero baseline proof")
        for delay in WAITS:
            key = f"X5-k{capacity}-l{delay}"
            build = qualified / "builds" / key
            fixture = qualified / "proofs-a02" / key / "qualification.json"
            hashes = accepted["hardware"][key]
            require(digest(build / "build.json") == hashes["build"]
                    and digest(fixture) == hashes["qualification"], f"unqualified simulator or fixture: {key}")
            info = read(build / "build.json")
            overlay = build / "overlay"
            integration = read(overlay / "integration.json")
            executable = overlay / "sim/verilator/wkdir" / f"{integration['configuration']}_testbench/Vtestbench"
            require(digest(overlay / "integration.json") == info["integration_sha256"]
                    and digest(executable) == info["simulator_sha256"], f"changed simulator: {key}")
            print(key, "QUALIFIED", flush=True)


def infer(project, qualified, capacity, delay, suffix):
    attempt = name(capacity, delay, suffix)
    status = project / "attempts" / attempt / "status.json"
    if status.exists():
        require(read(status)["status"] == "PASS", f"inspect previous attempt: {attempt}")
        return attempt
    print(attempt, "START", flush=True)
    with (project / "logs" / f"{attempt}.log").open("x") as stream:
        subprocess.run([sys.executable, "-u", str(project / "runner/full.py"), str(project),
                        "layer", str(capacity), str(delay), attempt, str(qualified / "proofs-a02"),
                        "--bridge", str(project / "exports/combined"),
                        "--qualified-project", str(qualified)], stdout=stream, stderr=subprocess.STDOUT, check=True)
    proof = read(status)
    require(proof["status"] == "PASS", f"failed full inference: {attempt}")
    print(attempt, proof["cycles"], "PASS", flush=True)
    return attempt


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for field in ("project", "seven", "nine"):
        cli.add_argument(field, type=Path)
    cli.add_argument("--workers", type=int, choices=(1, 2, 3), default=3)
    cli.add_argument("--preflight-only", action="store_true")
    args = cli.parse_args()
    project, seven, nine = (p.resolve() for p in (args.project, args.seven, args.nine))
    if args.preflight_only:
        preflight(project, seven, nine)
        return
    (project / "logs").mkdir(exist_ok=True)
    with (project / "queue.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        preflight(project, seven, nine)
        failures = []
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            nominal = {(cap, wait): pool.submit(infer, project, seven if cap == 16 else nine,
                                                 cap, wait, "a01") for cap, wait in NOMINAL}
            repeats = []
            for cap, wait in REPEATS:
                if nominal[cap, wait].exception() is None:
                    repeats.append(pool.submit(infer, project, nine, cap, wait, "a02"))
            for future in (*nominal.values(), *repeats):
                if exc := future.exception():
                    failures.append(str(exc))
        require(not failures, "Incomplete queue: " + "; ".join(failures))


if __name__ == "__main__":
    main()
