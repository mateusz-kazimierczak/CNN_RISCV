"""Validate the independent full RTL correctness runs for two reference inputs."""

import argparse
from pathlib import Path

from .collect import OUT, WORK, replay
from tools.cvw.post_x5.stage10.collect import copy_set

CASES = ("random_42", "random_deadbeef")
ATTEMPT_FILES = (
    "status.json", "runs/run.json", "runs/metrics.json", "runs/events.json",
    "runs/custom-metrics.json", "runs/bank-metrics.json", "runs/output.bin",
    "runs/simulation.log", "inputs/contract.json", "inputs/capture.json",
    "inputs/units.txt", "inputs/units.json",
)


def main(output):
    export = replay.read(WORK / "exports/combined/contract.json")["X5"]
    results = {}
    project = WORK / "alternate"
    for name in CASES:
        root = project / "attempts" / (name + "-a01")
        input_dir = project / "inputs" / name
        status = replay.read(root / "status.json")
        run = replay.read(root / "runs/run.json")
        capture = replay.read(root / "inputs/capture.json")
        contract = replay.read(root / "inputs/contract.json")
        units = replay.read(root / "inputs/units.json")
        events = replay.read(root / "runs/events.json")
        replay.require(
            status["status"] == run["status"] == "PASS"
            and run["elf_sha256"] == contract["X5"]["elf_sha256"]
            == replay.digest(input_dir / "X5.elf")
            and capture["original_elf_sha256"] == export["elf_sha256"]
            and capture["case"] == name
            and replay.digest(input_dir / "run1.pcs.csv")
            == replay.digest(input_dir / "run2.pcs.csv") == capture["capture_id"]
            and replay.digest(input_dir / "run1.events.csv")
            == replay.digest(input_dir / "run2.events.csv")
            and replay.digest(root / "runs/output.bin")
            == run["output_sha256"] == contract["expected_output_sha256"]
            and run["output_bytes_compared"] == 1000
            and replay.digest(root / "runs/events.json") == run["events_sha256"]
            and len(units) == len(events["units"]) == 64
            and all(u["instructions"] == e["instructions"]
                    for u, e in zip(units, events["units"], strict=True)),
            f"alternate full inference {name}",
        )
        dest = output / "additional-inputs" / name
        copy_set(root, dest, ATTEMPT_FILES)
        copy_set(input_dir, dest / "spike", (
            "target.cc", "regions.txt", "ordinary.log", "run1.log", "run2.log",
            "run1.events.csv", "run2.events.csv", "run1.pcs.csv", "run2.pcs.csv",
            "expected-output.bin",
        ))
        results[name] = {"status": "PASS", "input_sha256": capture["input_sha256"],
                         "output_sha256": run["output_sha256"], "linked_units": len(units),
                         "output_bytes": run["output_bytes_compared"]}
    replay.write(output / "additional_input_status.json", results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUT)
    main(parser.parse_args().output)
