"""Check matched replay receipts and freeze beneficial pointwise blocks."""

import csv
from pathlib import Path
import shutil

from .screen import HIST, LABELS, NODES, WORK, replay

OUT = HIST / "stage-11"
FIELDS = ("cycles", "instructions", "load_use", "d_cache_wait", "ahb_read_beats",
          "d_read_fills", "d_write_fills")


def replay_results():
    rows = {}
    fixed = None
    for label in LABELS:
        data = WORK / "replay" / label
        rtl = data / "rtl-a01"
        receipt = replay.read(rtl / "receipt.json")
        checks = {"events.json": "events_sha256", "rtl.log": "log_sha256",
                  "windows.txt": "windows_sha256"}
        replay.require(receipt["state"] == "PASS" and all(
            replay.digest(rtl / name) == receipt[key] for name, key in checks.items()
        ), "replay evidence")
        identity = receipt["simulator_sha256"], tuple(receipt["nodes"])
        if fixed is None:
            fixed = identity
        replay.require(identity == fixed, "replay hardware or window order differs")
        events = replay.read(rtl / "events.json")
        settings = replay.read(WORK / (label + ".json")) if label != "control" else {}
        rows[label] = {
            node: {"shape": settings.get(str(node)), **{key: unit[key] for key in FIELDS}}
            for node, unit in zip(receipt["nodes"], events["units"], strict=True)
        }
        proof = OUT / "replay" / label
        proof.mkdir(parents=True, exist_ok=True)
        for source in (data/"workload.json", data/"independent.json",
                       *(rtl/name for name in ("receipt.json", *checks))):
            shutil.copyfile(source, proof / source.name)
    return rows


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rows = replay_results()
    shape = {}
    decisions = {}
    with (OUT / "macro_screen.csv").open("w", newline="") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(("node", "candidate", "pixels", "channels", *FIELDS))
        for node in NODES:
            baseline = rows["control"][node]
            eligible = [label for label in LABELS
                        if label == "control" or rows[label][node]["shape"]]
            for label in eligible:
                row = rows[label][node]
                writer.writerow((node, label, *(row["shape"] or ("", "")),
                                 *(row[key] for key in FIELDS)))
            winner = min(eligible, key=lambda label: rows[label][node]["cycles"])
            close = rows[winner][node]["cycles"] >= 0.99 * baseline["cycles"]
            if winner != "control" and not close:
                shape[str(node)] = rows[winner][node]["shape"]
            decisions[str(node)] = {"winner": winner,
                                    "advance": str(node) in shape,
                                    "control_cycles": baseline["cycles"],
                                    "winner_cycles": rows[winner][node]["cycles"]}
    replay.write(OUT / "selection.json", {"status": "PASS", "policy": shape, "nodes": decisions})


if __name__ == "__main__":
    main()
