"""Run the 64 KiB scheduled delay cells behind the stock zero and shared WSL budget gates."""

import argparse
from pathlib import Path
import subprocess
import sys
import time
from build import read, require


def pool_size(bridge, qualified, stock, anchor):
    # Reserve active and queued independent work, including its final repeat.
    # Keep a stock lane through the zero repeat and one for the 16 KiB chain.
    second = False
    for p in stock.glob("*/validation.json"):
        if p.parent == anchor or "repeat" not in p.parent.name:
            continue
        s = read(p)
        if (
            s.get("status") == "PASS"
            and s.get("elf_sha256") == read(anchor / "validation.json")["elf_sha256"]
            and s.get("events_sha256")
            == read(anchor / "validation.json")["events_sha256"]
        ):
            second = True
    small_done = (bridge / "attempts/layer-k16-l5-a01/bridge.json").is_file()
    planned = {
        f"{policy}-k{cap}-l{delay}-a01"
        for policy, cap in (("B1", 16), ("original", 16), ("mixed", 16), ("mixed", 64))
        for delay in (0, 5, 10, 20)
    } | {"mixed-k16-l20-a02"}
    finished = {
        p.parent.name
        for p in (qualified / "attempts").glob("*/validation.json")
        if read(p)["status"] == "PASS"
    }
    independent_lanes = min(4, len(planned - finished))
    return 6 - independent_lanes - int(not second) - int(not small_done)


def main(a):
    project = a.project.resolve()
    qualified = a.qualified.resolve()
    stock = a.stock_attempts.resolve()
    anchor = stock / "layer-64-a01"
    while not (anchor / "validation.json").is_file():
        time.sleep(30)
    require(read(anchor / "validation.json")["status"] == "PASS", "stock bridge zero")
    ids = read(project / "exports/layer/contract.json")["X5"]
    args = [
        sys.executable,
        str(project / "runner/bridge.py"),
        str(project),
        str(qualified),
        str(qualified / "proofs-a02"),
        str(project / "exports/layer"),
        str(anchor / "runs"),
        "layer",
        "64",
    ]
    ident = ["--elf-sha256", ids["elf_sha256"], "--capture-id", ids["capture_id"]]
    zero = "layer-k64-l0-a01"
    if not (project / "attempts" / zero / "bridge.json").is_file():
        cmd = (
            args
            + ["0", zero]
            + ident
            + [
                "--equivalence",
                str(qualified / "attempts/mixed-k64-l0-a01/runs"),
                str(a.geometry_runs.resolve()),
            ]
        )
        with (project / "logs" / (zero + ".log")).open("x") as out:
            subprocess.run(cmd, stdout=out, stderr=subprocess.STDOUT, check=True)
    jobs = [(20, "a01"), (10, "a01"), (5, "a01"), (20, "a02")]
    live = {}
    while jobs or live:
        for n, p in list(live.items()):
            if p.poll() is not None:
                require(
                    p.returncode == 0
                    and (project / "attempts" / n / "bridge.json").is_file(),
                    "bridge failed: " + n,
                )
                print(n, "PASS", flush=True)
                del live[n]
        while jobs and len(live) < pool_size(project, qualified, stock, anchor):
            delay, repeat = jobs[0]
            if (
                repeat == "a02"
                and not (project / "attempts/layer-k64-l20-a01/bridge.json").is_file()
            ):
                break
            name = f"layer-k64-l{delay}-{repeat}"
            jobs.pop(0)
            if (project / "attempts" / name / "bridge.json").is_file():
                continue
            cmd = args + [str(delay), name] + ident + ["--zero-attempt", zero]
            if repeat == "a02":
                cmd += ["--repeat-of", "layer-k64-l20-a01"]
            with (project / "logs" / (name + ".log")).open("x") as out:
                live[name] = subprocess.Popen(cmd, stdout=out, stderr=subprocess.STDOUT)
            print(name, "RUNNING", flush=True)
        if jobs or live:
            time.sleep(30)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for field in ["project", "qualified", "stock_attempts", "geometry_runs"]:
        p.add_argument(field, type=Path)
    main(p.parse_args())
