"""WSL queue for the Stage 9 scheduled ELF, using the frozen Stage 7 runner."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import sys
from threading import BoundedSemaphore

from build import build, digest, read, require
from fixtures import qualify

DELAYS = (0, 20, 10, 5)
ELF = "74167b16afd184965b8ef7f1d1797078217f8e87ee57a01dfe250524caf70029"
CAPTURE = "b3d51862d158fbe4a4236f6d45c53a84b765e13bc226c6af3c77f699c3fdfe48"


def run(project, export, historical, workers):
    proofs = project / "proofs-a02"
    source = Path(__file__).resolve().parent
    require(digest(export / "X5.elf") == ELF and
            read(export / "capture.json")["capture_id"] == CAPTURE, "scheduled export")
    zero_name = "mixed-k16-l0-a01"
    old = historical / "attempts" / zero_name / "validation.json"
    certified = read(old)
    require(certified["status"] == "PASS" and certified["historical_complete_events_exact"]
            and certified["events_sha256"] == "aa1930218eab624ae356de2ada960be974c165b0d44aa0078fc940b6425abbac",
            "historical Stage 7 reference")
    target = project / "attempts" / zero_name
    target.mkdir(parents=True, exist_ok=True)
    (target / "validation.json").write_bytes(old.read_bytes())
    (project / "logs").mkdir(exist_ok=True)
    slots = BoundedSemaphore(workers)

    def infer(kib, delay, repeat=False):
        name = f"layer-k{kib}-l{delay}-" + ("a02" if repeat else "a01")
        validated = project / "attempts" / name / "validation.json"
        if validated.is_file():
            require(read(validated)["status"] == "PASS", name)
            return
        with slots, (project / "logs" / (name + ".log")).open("x") as log:
            print(name, "RUNNING", flush=True)
            subprocess.run([sys.executable, str(source / "full.py"), str(project), "layer",
                            str(kib), str(delay), name, str(proofs), "--bridge", str(export)],
                           stdout=log, stderr=subprocess.STDOUT, check=True)
            print(name, read(validated)["cycles"], "PASS", flush=True)

    futures = []
    with ThreadPoolExecutor(max_workers=workers) as executor:
        for kib in (8, 32):
            for delay in DELAYS:
                key = f"X5-k{kib}-l{delay}"
                if not (project / "builds" / key / "build.json").is_file():
                    build(project, "X5", kib, delay)
                if not (proofs / key / "qualification.json").is_file():
                    with slots:
                        qualify(project, key, proofs / key)
                print(key, "QUALIFIED", flush=True)
                if delay == 0:
                    futures.append(executor.submit(infer, kib, 0))
            for delay in DELAYS[1:]:
                futures.append(executor.submit(infer, kib, delay))
        # The already-qualified 16 KiB latency winner and 64 KiB cycle winner
        # have stock/observer repeats. Repeat the new qualified efficiency
        # candidate at the reference point and the highest memory wait.
        for delay in (0, 20):
            futures.append(executor.submit(infer, 8, delay, True))
        for future in futures:
            future.result()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("project", "export", "historical"):
        parser.add_argument(field, type=Path)
    parser.add_argument("--workers", type=int, choices=(1, 2, 3), default=3)
    args = parser.parse_args()
    run(args.project.resolve(), args.export.resolve(), args.historical.resolve(), args.workers)
