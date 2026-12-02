"""WSL supervisor. At most four full model simulations. Every admission is gated."""

import argparse
import concurrent.futures
import subprocess
import sys
import time
from pathlib import Path
from build import read, save

JOBS = [
    (p, k, 0, "a01")
    for p, k in [("mixed", 16), ("original", 16), ("mixed", 64), ("B1", 16)]
]
JOBS += [
    ("mixed", 16, 20, "a01"),
    ("original", 16, 20, "a01"),
    ("mixed", 64, 20, "a01"),
    ("B1", 16, 20, "a01"),
    ("B1", 16, 10, "a01"),
    ("mixed", 16, 10, "a01"),
    ("mixed", 64, 10, "a01"),
    ("original", 16, 10, "a01"),
    ("B1", 16, 5, "a01"),
    ("mixed", 16, 5, "a01"),
    ("mixed", 64, 5, "a01"),
    ("original", 16, 5, "a01"),
    ("mixed", 16, 20, "a02"),
]


def launch(project, proofs, runner, job):
    policy, cap, delay, repeat = job
    name = f"{policy}-k{cap}-l{delay}-{repeat}"
    core = "B1" if policy == "B1" else "X5"
    directory = project / "attempts" / name
    if (directory / "validation.json").exists():
        if read(directory / "validation.json")["status"] == "PASS":
            return
    needed = [
        proofs / f"{core}-k{cap}-l{level}" / "qualification.json"
        for level in ([0, 5, 10, 20] if delay else [0])
    ]
    if delay:
        needed.append(project / "attempts/mixed-k16-l0-a01/validation.json")
    while not all(p.is_file() for p in needed):
        time.sleep(5)
    cmd = [
        sys.executable,
        str(runner),
        str(project),
        policy,
        str(cap),
        str(delay),
        name,
        str(proofs),
    ]
    with (project / "logs" / (name + ".log")).open("x") as log:
        subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, check=True)
    print(name, "PASS", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("project", type=Path)
    p.add_argument("proofs", type=Path)
    p.add_argument("runner", type=Path)
    a = p.parse_args()
    (a.project / "logs").mkdir(exist_ok=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        jobs = {
            pool.submit(launch, a.project, a.proofs, a.runner, job): job for job in JOBS
        }
        for completed in concurrent.futures.as_completed(jobs):
            completed.result()
