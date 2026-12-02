"""Recover hot issued instructions from linked full ELFs and independent PC histograms."""

import argparse
from collections import defaultdict
import csv
import re

from evidence import (
    NODES,
    RESULTS,
    STAGE4,
    TILES,
    WORK,
    classify,
    digest,
    disassemble,
    read,
    require,
    table,
)


def registers(operands):
    return re.findall(r"\bx\d+\b", operands)


def hot_group(ins, counts):
    """Select the most frequently visited straight-line MAC group; include outlined callees."""
    active = sorted(pc for pc, cnt in counts.items() if cnt)
    blocks = []
    block = []
    for pc in active:
        if block:
            prev = ins[block[-1]]
            if (
                block[-1] + prev["length"] != pc
                or classify(prev["mnemonic"]) in ("conditional_branch", "jump")
                or prev["mnemonic"].startswith(
                    ("bne", "beq", "blt", "bge", "c.b", "jal", "c.j")
                )
            ):
                blocks.append(block)
                block = []
        block.append(pc)
    blocks.append(block)

    def mac_visits(pcs):
        return sum(counts[pc] for pc in pcs if ins[pc]["mnemonic"] == "xqmac8")

    block = max(blocks, key=mac_visits)
    mac = [j for j, pc in enumerate(block) if ins[pc]["mnemonic"] == "xqmac8"]
    require(mac, "no executed packed MAC")
    # Include setup loads in the reduction group, excluding bias/prologue activity.
    begin = next(
        (j for j, pc in enumerate(block[: mac[0]]) if ins[pc]["mnemonic"] == "xldpi"),
        max(0, mac[0] - 8),
    )
    return block[begin : mac[-1] + 1]


def output(labels):
    sites, asm = [], []
    events = {
        int(r["node"]): int(r["load_use"])
        for r in csv.DictReader((STAGE4 / "full_model_operator_counters.csv").open())
        if r["configuration"] == "mixed"
    }
    for label in labels:
        model = WORK / label
        summary = read(model / "full-summary/summary.json")
        profile = model / "full-profiles" / summary["capture_id"]
        require(
            digest(profile / "run1.pcs.csv") == digest(profile / "run2.pcs.csv"),
            "independent profile mismatch",
        )
        counts = defaultdict(dict)
        with (profile / "run1.pcs.csv").open() as f:
            for r in csv.DictReader(f):
                counts[int(r["event_id"])][int(r["pc"], 0)] = int(r["count"])
        ins = disassemble(model / "rv64/a0.elf")
        for eid, unit in enumerate(summary["units"], 1):
            (n,) = unit["nodes"]
            if n not in NODES:
                continue
            freq = counts[eid]
            hot = hot_group(ins, freq)
            base = dict(
                configuration=label,
                node=n,
                tile=TILES.get(n, "2x4"),
                symbol=unit["symbol"],
                loop_first=hex(hot[0]),
                loop_last=hex(hot[-1]),
                baseline_unit_load_use=events[n],
            )
            kinds = [
                k
                for k in freq
                if classify(ins[k]["mnemonic"]) in ("load", "store")
                and "(x2)" in ins[k]["operands"]
            ]
            static = len(kinds)
            dynamic = sum(freq[k] for k in kinds)
            for j, pc in enumerate(hot):
                inst = ins[pc]
                asm.append(
                    dict(
                        **base,
                        ordinal=j,
                        pc=hex(pc),
                        mnemonic=inst["mnemonic"],
                        operands=inst["operands"],
                        executions=freq[pc]
                    )
                )
                if classify(inst["mnemonic"]) != "load":
                    continue
                regs = registers(inst["operands"])
                for rd, role in [
                    (regs[0], "loaded value"),
                    *(
                        [(regs[1], "post-increment updated base")]
                        if inst["mnemonic"] == "xldpi"
                        else []
                    ),
                ]:
                    for k in range(j + 1, len(hot)):
                        here = ins[hot[k]]
                        reader = registers(here["operands"])
                        if not reader:
                            continue
                        op = here["mnemonic"]
                        # RISC-V stores/branches read all operands. Xqmac8 also reads its old rd.
                        inputs = (
                            reader
                            if op == "xqmac8"
                            or classify(op) in ("store", "conditional_branch")
                            else reader[1:]
                        )
                        if rd in inputs:
                            sites.append(
                                dict(
                                    **base,
                                    producer_pc=hex(pc),
                                    load=inst["mnemonic"],
                                    producer_operands=inst["operands"],
                                    register=rd,
                                    result=role,
                                    consumer_pc=hex(hot[k]),
                                    consumer=op,
                                    consumer_operands=here["operands"],
                                    intervening_instructions=k - j - 1,
                                    producer_visits=freq[pc],
                                    unit_static_stack_sites=static,
                                    unit_dynamic_stack_accesses=dynamic,
                                    recurrence="same group; one increment of eight bytes per stream per group",
                                    per_pc_rtl_interlocks="unmeasured"
                                )
                            )
                            break
                        if reader[0] == rd or (op == "xldpi" and rd in reader[1:2]):
                            break
    table(RESULTS / "dependency_sites.csv", sites)
    table(RESULTS / "linked_schedule.csv", asm)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("labels", nargs="+")
    output(parser.parse_args().labels)
