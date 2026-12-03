"""Recompute the final combined policy's canonical operator deltas."""

import csv

from .collect import OUT, case, replay
from tools.cvw.post_x5.stage10.compare import FIELDS, load
from tools.cvw.post_x5.stage10.screen import FROZEN


def main():
    anchor_units, anchor = load(FROZEN / "full-rtl/layer-a01")
    final_units, final = load(OUT / "full-rtl" / case(16, 0))
    replay.require(anchor["geometry"] == final["geometry"], "geometry mismatch")
    with (OUT / "combined_operator_counters.csv").open("w", newline="") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["node", "symbol", *(f"{prefix}_{event}" for event in FIELDS
                                             for prefix in ("reference", "combined", "saved"))])
        for before, after, a, b in zip(anchor_units, final_units, anchor["units"],
                                       final["units"], strict=True):
            replay.require(before["nodes"] == after["nodes"]
                           and before["symbol"] == after["symbol"], "operator mapping changed")
            writer.writerow([after["nodes"][0], after["symbol"],
                             *(count for event in FIELDS
                               for count in (a[event], b[event], a[event]-b[event]))])


if __name__ == "__main__":
    main()
