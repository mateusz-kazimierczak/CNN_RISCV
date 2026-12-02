"""Rank only matched screening cycles, and freeze the two eligible all-node runs."""

import json
from evidence import RESULTS, SCREEN, batch, read, require, write


def select():
    scores = {}
    digests = {}
    for label in ("S0", "S1", "S2", "S3", "S4"):
        rows = [r for r in batch(label, "screen") if r["node"] in SCREEN]
        require([r["node"] for r in rows] == SCREEN, "incomplete screen")
        scores[label] = {
            k: sum(r[k] for r in rows)
            for k in (
                "cycles",
                "instructions",
                "load_use",
                "d_cache_wait",
                "stack_loads",
                "stack_stores",
            )
        }
        digests[label] = rows[0]["receipt_sha256"]
    order = sorted(
        (
            s
            for s in scores
            if s != "S0" and scores[s]["cycles"] < scores["S0"]["cycles"]
        ),
        key=lambda s: (scores[s]["cycles"], s),
    )
    selected = order[:2]
    record = dict(
        status="FROZEN_BEFORE_REMAINING_CANDIDATES",
        screen=SCREEN,
        selection_rule="Lowest summed cycles on the 13 matched representative windows; advance at most two distinct net winners.",
        rank=order,
        advance=selected,
        scores=scores,
        rtl_receipt_sha256=digests,
    )
    target = RESULTS / "screen_selection.json"
    if target.exists():
        require(read(target) == record, "screen selection drift")
    else:
        write(target, record)
    return record


if __name__ == "__main__":
    print(json.dumps(select(), indent=2))
