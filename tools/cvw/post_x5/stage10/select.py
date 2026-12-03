"""Verify replay receipts, rank the funnel and freeze an opt-in residual policy."""

import argparse
import csv
from pathlib import Path

from .screen import DEPTHWISE, POLICIES, WORK, replay

RESULTS = WORK.parents[3] / "results/experiments/post-x5/stage-10"
KERNEL_LABELS = tuple(label for label in POLICIES if label != "control")


def load(label, all_depthwise=False):
    name = "D0" if label == "control" else label
    root = WORK / "replay" / (name + ("-all" if all_depthwise else ""))
    attempt = "rtl-a02" if label == "control" and not all_depthwise else "rtl-a01"
    receipt = replay.read(root / attempt / "receipt.json")
    independent = root / "independent.json"
    events = root / attempt / "events.json"
    log = root / attempt / "rtl.log"
    expected = replay.read(independent)
    replay.require(
        receipt["state"] == "PASS"
        and replay.digest(independent) == receipt["independent_sha256"]
        and replay.digest(events) == receipt["events_sha256"]
        and replay.digest(log) == receipt["log_sha256"],
        f"{label} replay receipt",
    )
    parsed = replay.read(events)
    rows = {}
    for unit, observed in zip(expected["rows"], parsed["units"], strict=True):
        node = unit["node"]
        replay.require(node not in rows and unit["instructions"] == observed["instructions"],
                       f"{label} node {node}")
        rows[node] = observed
    return rows, receipt["simulator_sha256"]


def matched(labels, all_depthwise=False):
    rows = {}
    anchor = None
    for label in labels:
        rows[label], simulator = load(label, all_depthwise)
        if anchor is None:
            anchor = simulator
        replay.require(
            anchor == simulator and tuple(rows[label]) == tuple(rows["control"]),
            "replay geometry or window sequence changed",
        )
    return rows


def write_table(path, rows):
    fields = ("label", "node", "policy", "cycles", "control_cycles", "saved_cycles",
              "instructions", "load_use", "store_load_interlock", "d_cache_wait",
              "ahb_read_beats", "xqmac8", "xdwmac8")
    with path.open("w", newline="") as destination:
        writer = csv.DictWriter(destination, fields, lineterminator="\n")
        writer.writeheader()
        for label, units in rows.items():
            for node, unit in units.items():
                control = rows["control"][node]["cycles"]
                writer.writerow({
                    "label": label, "node": node,
                    "policy": POLICIES[label].get(node, "reference"),
                    "control_cycles": control, "saved_cycles": control - unit["cycles"],
                    **{name: unit[name] for name in fields if name in unit},
                })


def advance():
    rows = matched(("control", *KERNEL_LABELS))
    write_table(RESULTS / "screen.csv", rows)
    cycle_sums = {label: sum(unit["cycles"] for node, unit in windows.items()
                             if node in DEPTHWISE) for label, windows in rows.items()}
    advancing = [
        label for label in sorted(KERNEL_LABELS, key=cycle_sums.__getitem__)
        if cycle_sums[label] < cycle_sums["control"]
    ][:2]
    family = {}
    for node in (1, 61):
        eligible = ("control", "ordered", "paired")
        label = min(eligible, key=lambda name: rows[name][node]["cycles"])
        if label != "control":
            family[str(node)] = POLICIES[label][node]
    replay.write(RESULTS / "advancement.json", {
        "depthwise_aggregate_cycles": cycle_sums,
        "advanced": advancing,
        "stem_and_fc": family,
        "basis": "matched complete-operator replay; ties retain earlier candidate",
    })
    return advancing, family


def select():
    advancing, selected = advance()
    if advancing:
        rows = matched(("control", *advancing), all_depthwise=True)
        write_table(RESULTS / "all_depthwise.csv", rows)
        for node in DEPTHWISE:
            label = min(rows, key=lambda name: rows[name][node]["cycles"])
            if label != "control":
                selected[str(node)] = POLICIES[label][node]
    replay.write(RESULTS / "selected_residual_policy.json", selected)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("advance", "select"))
    args = parser.parse_args()
    RESULTS.mkdir(parents=True, exist_ok=True)
    if args.action == "advance":
        labels, _ = advance()
        print(*labels)
    else:
        select()


if __name__ == "__main__":
    main()
