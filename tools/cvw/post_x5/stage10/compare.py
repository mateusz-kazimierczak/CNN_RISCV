"""Recompute the matched Stage 6 and Stage 10 operator counter comparison."""

import csv

from .screen import FROZEN, replay
from .select import RESULTS

FIELDS = ("cycles", "instructions", "load_use", "store_load_interlock",
          "d_cache_wait", "ahb_read_beats")


def load(root):
    run = replay.read(root / "runs/run.json")
    events = root / "runs/events.json"
    replay.require(run["status"] == "PASS"
                   and run["events_sha256"] == replay.digest(events), "full run evidence")
    return replay.read(root / "inputs/units.json"), replay.read(events)


def main():
    control_units, control = load(FROZEN / "full-rtl/layer-a01")
    policy_units, policy = load(RESULTS / "full-rtl/selected-a01")
    replay.require(control["geometry"] == policy["geometry"], "hardware geometry differs")
    with (RESULTS / "full_model_operators.csv").open("w", newline="") as stream:
        table = csv.writer(stream, lineterminator="\n")
        table.writerow(["node", "symbol", *(f"{side}_{event}" for event in FIELDS
                                           for side in ("stage6", "stage10", "saved"))])
        for before, after, older, newer in zip(
            control_units, policy_units, control["units"], policy["units"], strict=True
        ):
            replay.require(before["nodes"] == after["nodes"]
                           and before["symbol"] == after["symbol"], "operator mapping changed")
            table.writerow([after["nodes"][0], after["symbol"],
                            *(value for event in FIELDS
                              for value in (older[event], newer[event], older[event] - newer[event]))])


if __name__ == "__main__":
    main()
