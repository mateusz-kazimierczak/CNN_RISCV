"""Independently verify the integrated latency sweep against its frozen software, geometry and delay controls."""

import argparse
import json
from pathlib import Path
import re

import sys

# These scripts live beside published evidence. Keep interpreter caches out of its inventory.
sys.dont_write_bytecode = True
from review_stage7_full import ORACLE, PARTITION, load, matched, require, sha, table


def review(integration, stage5, stage6, stage7, interim):
    directory = integration / "latency-bridge"
    s6 = stage6 / "full-rtl/layer-a01"
    s7_inputs = load(s6 / "inputs/contract.json")
    capture = load(s6 / "inputs/capture.json")
    expected_units = load(s6 / "inputs/units.json")
    scheduled = load(s6 / "runs/run.json")
    rows = table(directory / "scheduled_latency.csv")
    op_rows = {
        (int(r["dcache_kib"]), int(r["delay"]), r["symbol"]): r
        for r in table(directory / "scheduled_latency_operators.csv")
    }
    cells = {}
    repeats = []
    for folder in sorted((directory / "receipts").iterdir()):
        br = load(folder / "bridge.json")
        cap, delay = br["capacity_kib"], br["delay"]
        key = cap, delay
        anchor = directory / "anchors" / f"layer-k{cap}" / "runs"
        upstream = s6 / "runs" if cap == 16 else integration / "zero-bridge/layer-64-a01/runs"
        require(
            sha(anchor / "run.json") == sha(upstream / "run.json") == br["zero_anchor_run_sha256"]
            and sha(anchor / "events.json")
            == sha(upstream / "events.json")
            == br["zero_anchor_events_sha256"],
            "matched stock zero anchor",
        )
        native = load(anchor / "events.json")
        require(
            br["zero_anchor_cycles"] == native["total"]["cycles"] and br["status"] == "PASS",
            "bridge status",
        )
        if delay:
            out = folder / "runs"
            info = folder / "inputs"
            v = load(folder / "validation.json")
            require(
                v == load(folder / "status.json")
                and v["status"] == "PASS"
                and br["source"] == "fresh RTL",
                "positive measurement",
            )
            for name in ("contract.json", "capture.json", "units.json", "units.txt"):
                require(sha(info / name) == sha(s6 / "inputs" / name), "schedule " + name)
            hw = stage7 / "hardware" / f"X5-k{cap}-l{delay}"
            r = load(out / "run.json")
            require(
                r["integration"] == load(hw / "integration.json")
                and r["simulator_sha256"]
                == r["expected_simulator_sha256"]
                == load(hw / "build.json")["simulator_sha256"],
                "qualified simulator and source",
            )
            log = (out / "simulation.log").read_text()
            wait, strobe = map(
                int,
                re.findall(r"STAGE7 RAM wait_edges=(\d+) committed_write_strobe_bytes=(\d+)", log)[
                    0
                ],
            )
            require(
                wait == v["ram_wait_edges"] and strobe == v["write_strobe_bytes"],
                "observer raw log",
            )
        else:
            out = anchor
            reuse = load(folder / "reuse.json")
            observer = stage7 / "receipts" / f"mixed-k{cap}-l0-a01" / "runs/events.json"
            stock = stage5 / "remote/attempts" / f"mixed-{cap}-a01" / "runs/events.json"
            require(
                sha(observer) == sha(stock) == reuse["exact_equivalence_control_events_sha256"]
                and reuse["upstream_run_sha256"] == sha(anchor / "run.json")
                and br["source"] == "matched upstream zero",
                "same-geometry observer qualification",
            )
            wait = strobe = None
        r = load(out / "run.json")
        actual = load(out / "events.json")
        t = actual["total"]
        require(
            r["status"] == "PASS"
            and r["workload"] == s7_inputs["X5"]
            and r["contract_sha256"] == scheduled["contract_sha256"]
            and r["elf_sha256"] == scheduled["elf_sha256"] == br["elf_sha256"]
            and br["capture_id"] == capture["capture_id"]
            and r["profile_units_sha256"] == sha(s6 / "inputs/units.txt"),
            "unchanged scheduled ELF",
        )
        require(
            r["output_sha256"] == sha(out / "output.bin") == ORACLE
            and r["output_bytes_compared"] == (out / "output.bin").stat().st_size == 1000
            and sha(out / "events.json") == br["events_sha256"] == r["events_sha256"],
            "raw event file and oracle",
        )
        require(
            actual["geometry"] == (native["geometry"] | {"ram_latency": delay})
            and actual["geometry"]["d_sets"] == 4 * cap
            and t["instructions"] == int(scheduled["metrics"]["instructions"]),
            "elaborated geometry/total retirements",
        )
        require(
            r["metrics"]["scope"] == scheduled["metrics"]["scope"]
            and int(r["metrics"]["cycles"]) == t["cycles"] == br["cycles"]
            and (load(out / "bank-metrics.json") | load(out / "custom-metrics.json"))
            == scheduled["metrics"]["custom_instructions"],
            "scope and forms",
        )
        require(len(actual["units"]) == len(expected_units) == 64, "64 linked windows")
        for i, unit in enumerate(actual["units"]):
            require(
                unit["instructions"] == expected_units[i]["instructions"]
                and all(
                    unit[n] == native["units"][i][n]
                    for n in ("instructions", "xqmac8", "xrequant", "xdwmac8")
                ),
                "unit form retirements",
            )
        for unit in [t, *actual["units"]]:
            require(
                sum(unit[n] for n in PARTITION) == unit["cycles"]
                and unit["retire_busy"] == unit["instructions"],
                "partition",
            )
        require(
            t["d_line_bus_completions"]
            == sum(
                t[k]
                for k in ("d_read_fills", "d_write_fills", "d_unclassified_fills", "d_writebacks")
            ),
            "line completions",
        )
        if delay:
            require(
                wait == delay * (t["ahb_read_beats"] + t["ahb_write_beats"])
                and strobe == t["ahb_write_bytes"],
                "in-window wait/nominal vs strobe bytes",
            )
        if br["repeat_of"]:
            nominal = directory / "receipts" / br["repeat_of"] / "runs"
            for filename in (
                "events.json",
                "metrics.json",
                "custom-metrics.json",
                "bank-metrics.json",
                "output.bin",
            ):
                require(
                    (out / filename).read_bytes() == (nominal / filename).read_bytes(),
                    "independent positive repeat",
                )
            repeats.append(
                {"key": key, "attempt": folder.name, "events_sha256": br["events_sha256"]}
            )
        else:
            require(key not in cells, "duplicate nominal")
            cells[key] = (t, actual["units"], wait, strobe, br)
    expected = {(k, d) for k in (16, 64) for d in (0, 5, 10, 20)}
    complete = set(cells) == expected and any(r["key"] == (64, 20) for r in repeats)
    require(interim or complete, "incomplete scheduled bridge or L20 repeat")
    require(len(rows) == len(cells) and len(op_rows) == 64 * len(cells), "published coverage")
    for row in rows:
        k, d = int(row["dcache_kib"]), int(row["delay"])
        t, units, wait, strobe, br = cells[k, d]
        zero = cells[k, 0][0]
        mixed = load(stage7 / "receipts" / f"mixed-k{k}-l{d}-a01" / "runs/events.json")["total"][
            "cycles"
        ]
        require(
            all(int(row[name]) == n for name, n in t.items())
            and matched(row["slowdown_vs_scheduled_zero"], t["cycles"] / zero["cycles"])
            and int(row["frozen_mixed_cycles_same_hardware_and_delay"]) == mixed
            and int(row["cycles_saved_vs_frozen_mixed"]) == mixed - t["cycles"]
            and matched(row["speedup_vs_frozen_mixed"], mixed / t["cycles"]),
            "matched table derivation",
        )
        require(
            (row["ram_wait_edges"] == row["actual_write_strobe_bytes"] == "")
            if not d
            else (
                int(row["ram_wait_edges"]) == wait
                and int(row["actual_write_strobe_bytes"]) == strobe
            ),
            "observed fields and omitted stock metrics",
        )
        for n, counts in enumerate(units):
            unit = op_rows[k, d, expected_units[n]["symbol"]]
            require(
                all(int(unit[name]) == value for name, value in counts.items()),
                "published operator counters",
            )
    return dict(
        status="PASS" if complete else "INTERIM",
        reviewer="/root/joint_cache",
        fixed_elf_sha256=scheduled["elf_sha256"],
        capture_id=capture["capture_id"],
        nominal_cells=len(cells),
        fresh_positive_cells=sum(bool(d) for k, d in cells),
        reused_zero_cells=sum(not d for k, d in cells),
        operator_rows=len(op_rows),
        repeats=repeats,
        cycles={f"{k}KiB-L{d}": v[0]["cycles"] for (k, d), v in sorted(cells.items())},
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for field in ("integration", "stage5", "stage6", "stage7"):
        p.add_argument(field, type=Path)
    p.add_argument("--interim", action="store_true")
    a = p.parse_args()
    print(json.dumps(review(a.integration, a.stage5, a.stage6, a.stage7, a.interim), indent=2))
