"""Bind the original combined export and archived WSL artifacts before upload."""

import argparse
import json
from pathlib import Path

from .matrix_run import CAPACITIES, CAPTURE, ELF, INSTRUCTIONS, ORACLE, WAITS, digest, read, require

ROOT = Path(__file__).resolve().parents[4]
HIST = ROOT / "results/experiments/post-x5"
ORIGINAL = HIST / "final-9-12"
EXPORT_FILES = ("X5.elf", "contract.json", "capture.json", "expected-output.bin", "units.txt", "units.json")
SOURCE_REVISION = "6c02ea99b0e2d6b1e4b42ddbc3229bf76cf42ce0"


def check_software(path):
    contract = read(path / "contract.json")
    capture = read(path / "capture.json")
    require(contract["X5"]["elf_sha256"] == ELF
            and contract["X5"]["capture_id"] == capture["capture_id"] == CAPTURE
            and int(contract["X5"]["expected_instructions"]) == INSTRUCTIONS
            and contract["expected_output_sha256"] == digest(path / "expected-output.bin") == ORACLE
            and (path / "expected-output.bin").stat().st_size == 1000
            and digest(path / "units.json") == capture["metadata_sha256"]
            and digest(path / "units.txt") == capture["unit_map_sha256"]
            and len(read(path / "units.json")) == 64, "unmatched software identity")
    return contract, capture


def accepted(export):
    check_software(export)
    require(digest(export / "X5.elf") == ELF, "original ELF is required")
    for file in EXPORT_FILES[1:]:
        require(digest(export / file) == digest(ORIGINAL / "software" / file), f"unmatched export file: {file}")
    hardware = {}
    for capacity in CAPACITIES:
        family = HIST / ("stage-7" if capacity == 16 else "stage-9")
        for wait in WAITS:
            label = f"X5-k{capacity}-l{wait}"
            build = family / "hardware" / label / "build.json"
            proof = family / "fixtures" / label / "qualification.json"
            require(read(proof)["status"] == "PASS" and read(proof)["hardware"] == read(build), label)
            hardware[label] = {"build": digest(build), "qualification": digest(proof)}
    anchor = read(HIST / "stage-7/receipts/mixed-k16-l0-a01/validation.json")
    require(anchor["status"] == "PASS" and anchor["historical_complete_events_exact"], "zero-delay anchor")
    tools = ROOT / "tools/cvw/post_x5"
    scripts = (tools / "stage7/build.py", tools / "stage7/full.py", tools / "final_round/matrix_run.py")
    return {"source_revision": SOURCE_REVISION, "export": {f: digest(export / f) for f in EXPORT_FILES},
            "runner": {p.name: digest(p) for p in scripts}, "hardware": hardware,
            "zero_baseline_events_sha256": anchor["events_sha256"]}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("export", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(accepted(args.export), indent=2, sort_keys=True) + "\n")
