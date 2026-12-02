"""Verify Stage 6 input, output, binaries and raw replay receipts before tabulation."""

import argparse
from collections import Counter, defaultdict
import csv
import gzip
import hashlib
import json
from pathlib import Path
import shutil

from study import ROOT as ROOT
from study import NODES, RESULTS, SCREEN, REMAIN, STAGE4, TILES, WORK, replay
from tools.cvw.post_x5.stage3_report import loaded_segments
from tools.cvw.post_x5.stage4.collect import table
from tools.profile_spike import Elf
from tools.xqmac8.analysis import classify, disassemble
from tools.xpostinc.contract import LOADS, STORES

read, write, require, digest = replay.read, replay.write, replay.require, replay.digest


def identity(elf):
    elf = Path(elf)
    sections = {}
    for name, section in Elf(elf).allocated().items():
        sections[name] = {k: v for k, v in section.items() if k != "bytes"}
        sections[name]["content_sha256"] = hashlib.sha256(section["bytes"]).hexdigest()
    return {**loaded_segments(elf), "allocated_sections": sections}


def compact(source, destination, names):
    destination.mkdir(parents=True, exist_ok=True)
    for name in names:
        file = source / name
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        if name.endswith(("pcs.csv", ".map")):
            # Stable bytes across repeat collection. Preserve both independent raw histograms.
            target.with_suffix(target.suffix + ".gz").write_bytes(
                gzip.compress(file.read_bytes(), mtime=0)
            )
        else:
            shutil.copyfile(file, target)


def frozen_inputs(label):
    fp = WORK / label
    for f in (
        "graph_ir.json",
        "prepared_ir.json",
        "kernel_plan.json",
        "memory_plan.json",
        "constants.cc",
        "constants.h",
        "kernel_memory_contracts.json",
        "model.h",
    ):
        require(
            digest(fp / f) == digest(WORK / "S0" / f), f"{label}: frozen {f} differs"
        )
    return fp


def batch(label, batch):
    work = WORK / "replay" / label / batch
    rtl = work / "rtl-a01"
    receipt, independent = read(rtl / "receipt.json"), read(work / "independent.json")
    expected_nodes = [*(SCREEN if batch == "screen" else REMAIN), 8]
    require(
        receipt["nodes"] == expected_nodes
        and receipt["state"] == "PASS"
        and read(rtl / "status.json")["state"] == "PASS"
        and read(work / "status.json")["state"] == "PASS",
        "missing successful batch",
    )
    for file, key in [
        (work / "rv64/replay.elf", "elf_sha256"),
        (work / "independent.json", "independent_sha256"),
        (rtl / "events.json", "events_sha256"),
        (rtl / "rtl.log", "log_sha256"),
        (rtl / "windows.txt", "windows_sha256"),
    ]:
        require(receipt[key] == digest(file), str(file))
    require(
        receipt["simulator_sha256"]
        == read(WORK / "soc/build.json")["sha256"]
        == digest(WORK / "soc/obj/Vkernel_window_tb"),
        "replay simulator drift",
    )
    require(independent["elf_sha256"] == receipt["elf_sha256"], "wrong independent ELF")
    original = read(WORK / "replay/S0" / batch / "independent.json")
    require(
        independent["pack_sha256"] == original["pack_sha256"]
        and independent["oracle_manifest_sha256"] == original["oracle_manifest_sha256"],
        "fixture drift",
    )
    for suffix in ("events.csv", "pcs.csv"):
        require(
            digest(work / ("run1." + suffix)) == digest(work / ("run2." + suffix)),
            "Spike repeat mismatch",
        )
    events = read(rtl / "events.json")
    require(
        events["geometry"]
        == read(STAGE4 / "full-rtl/local-mixed-a01/runs/events.json")["geometry"],
        "replay geometry change",
    )
    linked = disassemble(work / "rv64/replay.elf")
    histogram = defaultdict(Counter)
    with (work / "run1.pcs.csv").open() as stream:
        for pc_row in csv.DictReader(stream):
            event_id = int(pc_row["event_id"])
            if event_id % 2:
                ins = linked[int(pc_row["pc"], 0)]
                require(
                    (ins["bits"], ins["length"])
                    == (int(pc_row["bits"]), int(pc_row["length"])),
                    "Spike instruction differs from linked bytes",
                )
                histogram[event_id // 2][ins["mnemonic"]] += int(pc_row["count"])
    rows = []
    for r, b, e in zip(
        independent["rows"], original["rows"], events["units"], strict=True
    ):
        n = r["node"]
        require(
            (
                n,
                r["symbol"],
                r["input_hashes"],
                r["output_hash"],
                r["logical_macs"],
                r["outputs"],
            )
            == (
                b["node"],
                b["symbol"],
                b["input_hashes"],
                b["output_hash"],
                b["logical_macs"],
                b["outputs"],
            ),
            "operator identity changed",
        )
        require(
            r["instructions"] == e["instructions"]
            and r["opcodes"]["xqmac8"] == e["xqmac8"]
            and r["opcodes"]["xrequant"] == e["xrequant"],
            "instruction gate",
        )
        if n in NODES:
            require(
                r["opcodes"]["xqmac8"] * 8 == r["logical_macs"]
                and r["outputs"] == r["opcodes"]["xrequant"],
                "MAC/output count mismatch",
            )
        count = histogram[len(rows)]
        require(
            sum(count.values()) == e["instructions"], "incomplete operator PC histogram"
        )
        require(
            sum(count[k] for k in LOADS) == r["opcodes"]["xpostinc_load"]
            and sum(count[k] for k in STORES) == r["opcodes"]["xpostinc_store"],
            "postincrement mnemonic counts differ",
        )
        stacks = r["stack_sites"]
        rows.append(
            dict(
                schedule=label,
                batch=batch,
                node=n,
                tile=TILES.get(n, "2x4") if n != 8 else "depthwise",
                status="PASS",
                logical_macs=r["logical_macs"],
                outputs=r["outputs"],
                cpi=e["cycles"] / e["instructions"],
                **e,
                **{k: v for k, v in r["opcodes"].items() if k not in e},
                **{k: count[k] for k in (*LOADS, *STORES)},
                loads=r["loads"],
                stores=r["stores"],
                memory_instructions=r["loads"] + r["stores"],
                branch_instructions=e["branches"],
                node_symbol_bytes=r["symbol_bytes"],
                executed_code_bytes=r["executed_code_bytes"],
                stack_sites=len(stacks),
                stack_loads=sum(
                    s["count"] for s in stacks if classify(s["op"]) == "load"
                ),
                stack_stores=sum(
                    s["count"] for s in stacks if classify(s["op"]) == "store"
                ),
                input_sha256=" ".join(r["input_hashes"]),
                output_sha256=r["output_hash"],
                receipt_sha256=digest(rtl / "receipt.json"),
            )
        )
    retained = RESULTS / "replay" / label / batch
    compact(rtl, retained, ["receipt.json", "events.json", "rtl.log", "windows.txt"])
    compact(
        work,
        retained,
        [
            "independent.json",
            "run1.events.csv",
            "run2.events.csv",
            "run1.pcs.csv",
            "run2.pcs.csv",
            "ordinary.out",
            "run1.out",
            "run2.out",
            "regions.txt",
            "rv64/isa-audit.txt",
            "rv64/replay.map",
        ],
    )
    write(retained / "elf-identity.json", identity(work / "rv64/replay.elf"))
    return rows


def freeze(allrows):
    scores = defaultdict(dict)
    for row in allrows:
        if row["node"] in NODES:
            scores[row["schedule"]][row["node"]] = row["cycles"]
    require(len(scores["S0"]) == 32, "incomplete S0")
    eligible = {s: c for s, c in scores.items() if len(c) == 32}
    require(len(eligible) >= 2, "no qualifying schedule")
    require(
        set(eligible) == {"S0", *read(RESULTS / "screen_selection.json")["advance"]},
        "unexpected all-node survivors",
    )
    best = min(eligible, key=lambda s: sum(eligible[s].values()))
    policy = {}
    for n in NODES:
        winner = min(eligible, key=lambda s: (eligible[s][n], s != "S0", s))
        if winner != "S0":
            policy[str(n)] = winner
    record = dict(
        status="FROZEN_BEFORE_FULL_RTL",
        policy=policy,
        best_global=best,
        ordered_candidates=list(eligible),
        reference="S0",
        global_replay_cycles={s: sum(v.values()) for s, v in eligible.items()},
        policy_replay_cycles=sum(eligible[policy.get(str(n), "S0")][n] for n in NODES),
        replay_receipts=sorted({r["receipt_sha256"] for r in allrows}),
        rule="Per-node minimum complete-window cycles; S0 wins ties, then lexical schedule order. A full-run improvement and exact repeat are required to promote.",
    )
    target = RESULTS / "replay_selection.json"
    if target.exists():
        require(read(target) == record, "frozen policy changed")
    else:
        write(target, record)
    print(json.dumps(record, indent=2))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("labels", nargs="+")
    p.add_argument("--freeze", action="store_true")
    a = p.parse_args()
    rows = []
    for label in a.labels:
        frozen_inputs(label)
        for b in ("screen", "remaining"):
            if (WORK / "replay" / label / b / "rtl-a01/receipt.json").is_file():
                rows.extend(batch(label, b))
    require(rows, "no completed replays")
    table(RESULTS / "schedule_replay.csv", rows)
    if a.freeze:
        freeze(rows)


if __name__ == "__main__":
    main()
