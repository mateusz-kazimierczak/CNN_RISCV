"""Revalidate complete replay receipts and freeze a measured per-node X5 policy."""

import csv
import os
import json
import shutil
import sys
from pathlib import Path
from collections import Counter

ROOT = Path(__file__).resolve().parents[4]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
from compiler.build_evidence import digest
from tools.xqmac8.analysis import disassemble, classify
from tools.cvw.post_x5.stage4.replay import WORK, INITIAL, read, require, write

OUT = Path(
    os.environ.get("SALT_STAGE4_RESULTS", ROOT / "results/experiments/post-x5/stage-4")
).resolve()
TILES = ("2x4", "2x2", "1x4", "1x2", "4x2")
BATCHES = ("initial-a02", "remaining-a01")


def table(path, rows):
    with path.open("w", newline="") as stream:
        w = csv.DictWriter(stream, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def pointwise(plan):
    return {n["node"]: n for n in plan["nodes"] if "pointwise" in n["implementation"]}


def tile_of(node):
    choices = node["choices"]
    oc = next(
        int(c.rsplit("_", 1)[-1])
        for c in choices
        if c.startswith("output_channel_tile_")
    )
    pixels = (
        4
        if "spatial_pixel_tile_4" in choices
        else 2
        if "spatial_pixel_tile_2" in choices
        else 1
    )
    return f"{pixels}x{oc}"


def inventory():
    plan = read(WORK / "2x4/kernel_plan.json")
    nodes = pointwise(plan)
    rows = []
    for n, s in nodes.items():
        g = s["geometry"]
        _, h, w, d = g["input_shape"]
        _, _, _, c = g["output_shape"]
        rows.append(
            dict(
                node=n,
                height=h,
                width=w,
                spatial_pixels=h * w,
                input_channels=d,
                output_channels=c,
                outputs=h * w * c,
                logical_macs=h * w * d * c,
                odd_spatial_tail=h * w % 2,
                oc_remainder_mod4=c % 4,
                depth_remainder_mod8=d % 8,
                corrected_bias=s["corrected_bias_eligible"],
                accepted_tile=tile_of(s),
                postincrement="xpostinc_pointwise_groups_v1" in s["choices"],
                eligible_tiles="1x2 1x4 2x2 2x4",
                prototype="4x2",
                first_batch=n in INITIAL,
            )
        )
    table(OUT / "pointwise_nodes.csv", rows)
    return nodes


def assembly(work, expected):
    ins = disassemble(work / "rv64/replay.elf")
    counts = {}
    with (work / "run1.pcs.csv").open() as stream:
        for r in csv.DictReader(stream):
            eid = int(r["event_id"])
            if eid % 2:
                pc = int(r["pc"], 0)
                counts.setdefault(eid // 2, {})[pc] = int(r["count"])
    bynode = {}
    for i, j in enumerate(expected["rows"]):
        entries = []
        for pc, count in counts[i].items():
            inst = ins[pc]
            if (
                classify(inst["mnemonic"]) in ("load", "store")
                and "(x2)" in inst["operands"]
            ):
                entries.append(
                    dict(
                        pc=hex(pc),
                        mnemonic=inst["mnemonic"],
                        operands=inst["operands"],
                        count=count,
                        in_entry_function=j["entry"]
                        <= pc
                        < j["entry"] + j["symbol_bytes"],
                    )
                )
        bynode[j["node"]] = entries
    return bynode


def collect_batch(tile, batch, plan):
    work = WORK / tile / batch
    dest = work / "rtl-a01"
    receipt = read(dest / "receipt.json")
    require(
        receipt["state"] == "PASS" and read(dest / "status.json")["state"] == "PASS",
        "no completed RTL verification",
    )
    for path, key in [
        (work / "rv64/replay.elf", "elf_sha256"),
        (work / "independent.json", "independent_sha256"),
        (dest / "rtl.log", "log_sha256"),
        (dest / "events.json", "events_sha256"),
        (dest / "windows.txt", "windows_sha256"),
    ]:
        require(digest(path) == receipt[key], "receipt input changed " + str(path))
    ids = read(work / "independent.json")
    events = read(dest / "events.json")["units"]
    for suffix in ("pcs.csv", "events.csv"):
        require(
            digest(work / ("run1." + suffix)) == digest(work / ("run2." + suffix)),
            "source Spike repeats changed",
        )
    stack = assembly(work, ids)
    rows = []
    assembly_rows = []
    for r, e in zip(ids["rows"], events, strict=True):
        n = r["node"]
        if n == 8:
            continue
        require(r["instructions"] == e["instructions"], "Spike total disagreement")
        require(
            r["opcodes"]["xqmac8"] * 8 == r["logical_macs"],
            "pointwise executed arithmetic differs",
        )
        require(
            r["opcodes"]["xrequant"] == r["outputs"] and not r["opcodes"]["xdwmac8"],
            "pointwise opcode contract",
        )
        direct = [i for i in stack[n] if i["in_entry_function"]]
        repeated = sum(i["count"] for i in direct if i["count"] > 1)
        for site in stack[n]:
            assembly_rows.append(dict(node=n, tile=tile, batch=batch, **site))
        rows.append(
            dict(
                node=n,
                requested=tile,
                effective=tile_of(plan[n]),
                status="PASS",
                reason="",
                batch=batch,
                outputs=r["outputs"],
                logical_macs=r["logical_macs"],
                cycles=e["cycles"],
                instructions=e["instructions"],
                cycles_per_output=e["cycles"] / r["outputs"],
                cpi=e["cycles"] / e["instructions"],
                loads=r["loads"],
                stores=r["stores"],
                node_symbol_bytes=r["symbol_bytes"],
                executed_code_bytes=r["executed_code_bytes"],
                direct_stack_accesses=sum(i["count"] for i in direct),
                repeated_direct_stack_accesses=repeated,
                **r["opcodes"],
                **{
                    k: e[k]
                    for k in (
                        "i_fills",
                        "d_read_fills",
                        "d_write_fills",
                        "i_cache_wait",
                        "d_cache_wait",
                        "load_use",
                        "store_load_interlock",
                        "branch_mispredicts",
                    )
                },
                input_sha256=" ".join(r["input_hashes"]),
                output_sha256=r["output_hash"],
                receipt_sha256=digest(dest / "receipt.json"),
            )
        )
    compact = OUT / "receipts" / tile / batch
    compact.mkdir(parents=True, exist_ok=True)
    for f in ["receipt.json", "events.json", "rtl.log", "windows.txt"]:
        shutil.copyfile(dest / f, compact / f)
    for f in [
        "independent.json",
        "run1.events.csv",
        "run2.events.csv",
        "run1.pcs.csv",
        "run2.pcs.csv",
        "ordinary.out",
        "run1.out",
        "run2.out",
        "workload.json",
        "regions.txt",
    ]:
        shutil.copyfile(work / f, compact / f)
    return rows, assembly_rows


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    nodes = inventory()
    matrix = []
    sites = []
    verification = {}
    ref = WORK / "2x4"
    baseplan = read(ref / "kernel_plan.json")
    equal_files = (
        "graph_ir.json",
        "prepared_ir.json",
        "constants.cc",
        "constants.h",
        "model.h",
    )
    for tile in TILES:
        folder = WORK / tile
        current = read(folder / "kernel_plan.json")
        plan = pointwise(current)
        require(set(nodes) == set(plan), "eligibility changed")
        require(
            all(digest(folder / k) == digest(ref / k) for k in equal_files),
            "immutable input changed",
        )
        require(
            [n for n in current["nodes"] if n["node"] not in nodes]
            == [n for n in baseplan["nodes"] if n["node"] not in nodes],
            "nonpointwise selection changed",
        )
        maps = [read(d / "source_map.json") for d in [ref, folder]]
        for mapping in maps:
            for unit in mapping["nodes"]:
                del unit["line"], unit["end_line"]
        require(
            maps[0] == maps[1], "source-map node, tensor, symbol or storage changed"
        )
        memory = read(folder / "memory_plan.json")
        control = read(ref / "memory_plan.json")
        require(
            all(
                v == control[k]
                for k, v in memory.items()
                if k != "kernel_memory_sha256"
            ),
            "memory placement changed",
        )
        for batch in BATCHES:
            rows, asm = collect_batch(tile, batch, plan)
            matrix.extend(rows)
            sites.extend(asm)
        retain = OUT / "receipts" / tile / "software"
        retain.mkdir(parents=True, exist_ok=True)
        for name in (
            "verification.json",
            "rv64/build.json",
            "native/differential.json",
            "capture/differential.json",
            "sanitized/differential.json",
            "full-summary/summary.json",
            "manifest.json",
        ):
            shutil.copyfile(folder / name, retain / name.replace("/", "-"))
        summary = read(folder / "full-summary/summary.json")
        verification[tile] = dict(
            elf_sha256=summary["elf_sha256"],
            capture_id=summary["capture_id"],
            sections=read(folder / "rv64/build.json")["section_sizes"],
            verified_files={k: digest(folder / k) for k in equal_files},
            flags=read(folder / "kernel_plan.json")["nodes"][4]["choices"],
        )
    common = {}
    for row in matrix:
        n, t = row["node"], row["requested"]
        require(row["effective"] == t, "requested tile fell back")
        require(t not in common.setdefault(n, {}), "duplicate row")
        common[n][t] = row
    require(set(common) == set(nodes), "incomplete node coverage")
    overrides = {}
    compare = {}
    global_totals = Counter()
    for n, vals in common.items():
        require(set(vals) == set(TILES), "incomplete tile coverage")
        for k in ("outputs", "logical_macs", "input_sha256", "output_sha256"):
            require(len({r[k] for r in vals.values()}) == 1, "fixture or work differs")
        best = min(
            TILES,
            key=lambda t: (vals[t]["cycles"], t != "2x4", int(t[0]) * int(t[-1]), t),
        )
        if best != "2x4":
            overrides[str(n)] = best
        compare[str(n)] = dict(
            winner=best,
            cycles=vals[best]["cycles"],
            reference_cycles=vals["2x4"]["cycles"],
            saved=vals["2x4"]["cycles"] - vals[best]["cycles"],
        )
        for t, r in vals.items():
            global_totals[t] += r["cycles"]
            r["relative_cycles_vs_2x4"] = r["cycles"] / vals["2x4"]["cycles"]
        unmeasured = dict.fromkeys(matrix[0], "")
        unmeasured.update(
            node=n,
            requested="1x1",
            status="SKIPPED",
            reason="X3 selector requires a pointwise channel block of 2 or 4",
        )
        matrix.append(unmeasured)
    bestglobal = min(
        TILES, key=lambda t: (global_totals[t], t != "2x4", int(t[0]) * int(t[-1]), t)
    )
    table(
        OUT / "tile_replay_matrix.csv",
        sorted(matrix, key=lambda r: (r["node"], r["requested"])),
    )
    table(OUT / "assembly_stack_sites.csv", sites)
    write(OUT / "replay_controls.json", verification)
    policy = dict(
        default="2x4",
        overrides=overrides,
        decisions=compare,
        global_replay_cycles=dict(global_totals),
        best_global=bestglobal,
        predicted_saved_cycles=sum(v["saved"] for v in compare.values()),
        tie_break="fewest measured cycles; accepted tile, then fewer accumulators, then tile label",
        matrix_sha256=digest(OUT / "tile_replay_matrix.csv"),
    )
    policy_path = OUT / "tile_selection.json"
    require(
        not policy_path.exists() or read(policy_path) == policy,
        "attempt to change frozen policy",
    )
    write(policy_path, policy)
    print(
        json.dumps(
            {
                k: policy[k]
                for k in (
                    "overrides",
                    "best_global",
                    "global_replay_cycles",
                    "predicted_saved_cycles",
                )
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
