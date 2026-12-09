"""Submit and independently qualify the final matched clock cohort on ws24."""

import argparse
import fcntl
from pathlib import Path

from tools import nthu_synth as dc
from tools.cvw.post_x5.stage8.prepare import BUILD, read, require, save
from tools.cvw.post_x5.stage8.queue import check_inputs, stamp, supervise

HARDWARE = ("B0-d16k-w4-l64", "X4-d8k-w4-l64", "X4-d16k-w4-l64")
PERIODS = (22.5, 20)
LABELS = tuple(f"{hardware}-{period}ns" for period in PERIODS for hardware in HARDWARE)
PRIMARY_32 = "X4-d32k-w4-l64-25ns"


def record_plan(attempt, predecessor, smoke):
    plan = {"predecessor_queue": str(predecessor.resolve() / "queue.json"),
            "predecessor_trial": PRIMARY_32, "smoke_job": smoke,
            "ordered_trials": list(LABELS), "max_active_licensed_jobs": 1}
    path = attempt / "plan.json"
    if path.exists():
        require(read(path) == plan, f"existing queue plan differs: {path}")
    else:
        save(path, plan)


def prepare(smoke):
    site = dc.load_site()
    for hardware in HARDWARE:
        control = read(BUILD / "configs" / f"{hardware}-25ns.json")
        control_files = dc.package(control, site)
        for period in PERIODS:
            label = f"{hardware}-{period}ns"
            path = BUILD / "configs" / (label + ".json")
            config = {**control, "name": "final-" + label,
                      "clock": {**control["clock"], "period_ns": period}}
            if path.exists():
                require(read(path) == config, f"existing clock input differs: {path}")
            else:
                save(path, config)
            require(check_inputs(label, smoke) == config, f"unverified input: {label}")
            expected = dict(control_files)
            expected["scripts/config.tcl"] = control_files["scripts/config.tcl"].replace(
                b'set clock_period "25"\n', f'set clock_period "{period}"\n'.encode())
            require(dc.package(config, site) == expected, f"unmatched package: {label}")
            print(f"VERIFIED {label}", flush=True)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--attempt", type=Path, required=True)
    cli.add_argument("--after-stage8", type=Path, required=True)
    cli.add_argument("--archive", type=Path, required=True)
    cli.add_argument("--smoke-job", required=True)
    cli.add_argument("--prepare-only", action="store_true")
    args = cli.parse_args()
    prepare(args.smoke_job)
    if args.prepare_only:
        return
    args.attempt.mkdir(parents=True, exist_ok=True)
    with (args.attempt / "queue.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            record_plan(args.attempt, args.after_stage8, args.smoke_job)
            print("Waiting for the 32 KiB trial and any independent DDC reload", flush=True)
            with (args.after_stage8 / "queue.lock").open("a") as predecessor:
                fcntl.flock(predecessor, fcntl.LOCK_EX)
                row = read(args.after_stage8 / "queue.json")["rows"].get(PRIMARY_32, {})
                require(row.get("status") in {"PASS", "FAIL"},
                        "prior 32 KiB run has no verified terminal state")
                supervise(args.attempt, args.archive.resolve(), args.smoke_job,
                          False, primary=LABELS, sweep=())
        except Exception as exc:
            save(args.attempt / "queue-error.json", {"at_utc": stamp(),
                                                    "message": str(exc).splitlines()[0]})
            raise


if __name__ == "__main__":
    main()
