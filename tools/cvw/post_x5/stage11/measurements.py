"""Fetch and check matched full-model macro-block measurements."""

import argparse
import csv
from pathlib import Path
import sys

STAGE7 = Path(__file__).resolve().parents[1] / "stage7"
sys.path.insert(0, str(STAGE7))
from fetch import archive

from .screen import HIST, WORK, replay

OUT = HIST / "stage-11"
POINTS = ((16, 0), (8, 0), (16, 20), (8, 20))
RUN = ("run.json", "events.json", "custom-metrics.json", "bank-metrics.json",
       "simulation.log", "metrics.json", "output.bin")
INPUTS = ("contract.json", "capture.json", "units.json", "units.txt")


def case(capacity, delay):
    return f"layer-k{capacity}-l{delay}-a01"


def fetch(host, project, target, points):
    paths = {}
    for capacity, delay in points:
        name = case(capacity, delay)
        for suffix in ("status.json", "validation.json", *("runs/" + f for f in RUN),
                       *("inputs/" + f for f in INPUTS)):
            paths[f"attempts/{name}/{suffix}"] = target / name / suffix
    with archive(host, project, list(paths)) as tar:
        members = tar.getmembers()
        replay.require(sorted(m.name for m in members) == sorted(paths), "missing receipt")
        for member in members:
            replay.require(member.isfile(), "unexpected upstream receipt type")
            path = paths[member.name]
            path.parent.mkdir(parents=True, exist_ok=True)
            content = tar.extractfile(member).read()
            if path.exists():
                replay.require(path.read_bytes() == content, "changed archived bytes")
            else:
                path.write_bytes(content)


def verify(capacity, delay, path, software):
    proof = replay.read(path / "validation.json")
    run = replay.read(path / "runs/run.json")
    new = replay.read(path / "runs/events.json")
    audit = replay.read(path / "inputs/capture.json")
    contract = replay.read(path / "inputs/contract.json")
    expected = replay.read(software / "contract.json")
    current = new["total"]
    hardware = HIST / ("stage-7" if capacity == 16 else "stage-9")
    name = f"X5-k{capacity}-l{delay}"
    build = replay.read(hardware / "hardware" / name / "build.json")
    if capacity == 8:
        anchor = HIST / "stage-9/receipts" / case(capacity, delay) / "runs"
    else:
        bridge = HIST / "integration-5-8/latency-bridge"
        anchor = (bridge / "receipts" / case(capacity, delay) / "runs"
                  if delay else bridge / "anchors/layer-k16/runs")
    old = replay.read(anchor / "events.json")
    replay.require(
        proof == replay.read(path / "status.json")
        and proof["status"] == run["status"] == "PASS"
        and contract == expected
        and proof["simulator_sha256"] == run["simulator_sha256"] == build["simulator_sha256"]
        and replay.digest(path / "runs/events.json") == run["events_sha256"] == proof["events_sha256"]
        and replay.digest(path / "runs/output.bin") == expected["expected_output_sha256"]
        and run["output_bytes_compared"] == 1000
        and proof["capture_id"] == audit["capture_id"] == expected["X5"]["capture_id"]
        and int(expected["X5"]["expected_instructions"]) == current["instructions"]
        and new["geometry"] == old["geometry"],
        "full measurement identity",
    )
    counts = replay.read(path / "runs/custom-metrics.json") | replay.read(path / "runs/bank-metrics.json")
    units = replay.read(path / "inputs/units.json")
    replay.require(counts == expected["X5"]["custom_instructions"]
                   and len(units) == len(new["units"]) == 64
                   and all(unit["instructions"] == event["instructions"]
                           for unit, event in zip(units, new["units"], strict=True)),
                   "full custom or operator counts")
    if delay:
        replay.require(proof["ram_wait_edges"] == delay * (
            current["ahb_read_beats"] + current["ahb_write_beats"]
        ), "RAM wait invariant")
    return old["total"], current


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", nargs=2, metavar=("HOST", "PROJECT"))
    parser.add_argument("--software", type=Path, default=WORK / "exports/selected")
    args = parser.parse_args()
    root = OUT / "full-rtl"
    if args.fetch:
        fetch(*args.fetch, root, POINTS)
    fields = ("cycles", "instructions", "load_use", "store_load_interlock",
              "d_cache_wait", "ahb_read_beats", "ahb_write_beats")
    table = []
    for capacity, delay in POINTS:
        a, b = verify(capacity, delay, root / case(capacity, delay), args.software)
        row = {"dcache_kib": capacity, "additional_wait": delay}
        for key in fields:
            row.update({f"control_{key}": a[key], f"blocked_{key}": b[key],
                        f"saved_{key}": a[key] - b[key]})
        table.append(row)
    with (OUT / "full_cache_comparison.csv").open("w", newline="") as out:
        writer = csv.DictWriter(out, list(table[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(table)


if __name__ == "__main__":
    main()
