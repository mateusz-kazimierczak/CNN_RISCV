"""Publish compact residual-kernel evidence and check the full-run repeat."""

import argparse
import shutil

from .screen import WORK, replay
from .select import KERNEL_LABELS, RESULTS


def copy_set(source, destination, files):
    for name in files:
        out = destination / name
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / name, out)


def archive_screen():
    for label in ("control", *KERNEL_LABELS):
        name = "D0" if label == "control" else label
        base = WORK / "replay" / name
        suffix = "rtl-a02" if label == "control" else "rtl-a01"
        dest = RESULTS / "replay" / label
        copy_set(base, dest, ("workload.json", "independent.json", "ordinary.out",
                              "run1.events.csv", "run2.events.csv"))
        copy_set(base / suffix, dest / "rtl", ("receipt.json", "events.json", "rtl.log",
                                             "windows.txt"))


def archive_all_depthwise():
    path = RESULTS / "advancement.json"
    advanced = replay.read(path)["advanced"]
    if not advanced:
        return
    for label in ("control", *advanced):
        base = WORK / "replay" / (("D0" if label == "control" else label) + "-all")
        dest = RESULTS / "replay-all" / label
        copy_set(base, dest, ("workload.json", "independent.json", "ordinary.out",
                              "run1.events.csv", "run2.events.csv"))
        copy_set(base / "rtl-a01", dest / "rtl", ("receipt.json", "events.json",
                                               "rtl.log", "windows.txt"))


def full(attempt, label):
    src = WORK / "full/attempts" / attempt
    status = replay.read(src / "status.json")
    run = replay.read(src / "runs/run.json")
    reference = replay.read(WORK / "full/hardware/reference/run.json")
    contract = replay.read(src / "inputs/contract.json")
    expected = WORK / "full/inputs" / label / "expected-output.bin"
    replay.require(
        status["status"] == run["status"] == "PASS"
        and run["output_bytes_compared"] == 1000
        and replay.digest(src / "runs/output.bin") == replay.digest(expected)
        == run["output_sha256"] == contract["expected_output_sha256"]
        and replay.digest(src / "runs/events.json") == run["events_sha256"]
        == status["events_sha256"]
        and run["integration"] == reference["integration"]
        and run["workload"] == contract["X5"],
        "full matched run",
    )
    counter_files = ("events.json", "output.bin", "custom-metrics.json", "bank-metrics.json")
    files = ("status.json", *("runs/" + name for name in
             (*counter_files, "run.json", "metrics.json", "simulation.log")),
             *("inputs/" + name for name in ("contract.json", "capture.json", "units.json", "units.txt")))
    dest = RESULTS / "full-rtl" / attempt
    copy_set(src, dest, files)
    return {
        "cycles": int(run["metrics"]["cycles"]),
        "instructions": int(run["metrics"]["instructions"]),
        "sha256": {name: replay.digest(src / "runs" / name) for name in counter_files},
        "elf_sha256": run["elf_sha256"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay-only", action="store_true")
    parser.add_argument("--label", default="selected")
    parser.add_argument("--primary", default="selected-a01")
    parser.add_argument("--repeat", default="selected-a02")
    args = parser.parse_args()
    archive_screen()
    archive_all_depthwise()
    if args.replay_only:
        return
    primary = full(args.primary, args.label)
    repeated = full(args.repeat, args.label)
    replay.require(primary == repeated, "full repeat evidence differs")
    replay.write(RESULTS / "full_selection.json", {
        "status": "PASS", "frozen_stage6_cycles": 206417543,
        "promote_experimental_candidate": primary["cycles"] < 206417543,
        "primary": primary, "repeat": args.repeat,
    })


if __name__ == "__main__":
    main()
