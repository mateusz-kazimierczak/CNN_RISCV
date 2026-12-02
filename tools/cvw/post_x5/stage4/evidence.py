"""Archive reproducible hardware/software identities and exact opcode support."""

import csv
import platform
import subprocess
from pathlib import Path
import shutil
import sys
from collections import Counter

ROOT = Path(__file__).resolve().parents[4]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
from tools.cvw.post_x5.stage4.collect import (
    WORK,
    OUT,
    TILES,
    BATCHES,
    read,
    write,
    require,
    table,
    digest,
)
from tools.profile_spike import Elf
from tools.xqmac8.analysis import disassemble
from tools.xpostinc.contract import LOADS, STORES
from tools.xdwmac8.contract import NAMES


def archive():
    overlays = WORK / "soc/overlay"
    historical = read(ROOT / "results/cvw/full-x5/summary.json")["runs"]["X5"][
        "integration"
    ]
    actual = read(overlays / "integration.json")
    copied = {
        p: h
        for p, h in historical["files_sha256"].items()
        if p.startswith(("src/", "config/"))
    }
    require(
        copied and all(digest(overlays / k) == v for k, v in copied.items()),
        "frozen X5 hardware drift",
    )
    require(
        actual["configurations"]["arch_project_xdwmac8"]["sha256"]
        == historical["config_sha256"],
        "cache configuration drift",
    )
    receipt = OUT / "hardware"
    receipt.mkdir(exist_ok=True)
    shutil.copyfile(WORK / "soc/build.json", receipt / "replay-build.json")
    shutil.copyfile(overlays / "integration.json", receipt / "replay-integration.json")
    require(
        digest(ROOT / "tools/cvw/post_x5/stage4/kernel_window_tb.sv")
        == digest(WORK / "soc/kernel_window_tb.sv"),
        "replay source drift",
    )
    stage1 = Path(sys.argv[1]).resolve()
    require(
        digest(stage1 / "tools/cvw/post_x5/events.svh")
        == digest(ROOT / "tools/cvw/post_x5/events.svh"),
        "stage1 event sources differ",
    )
    shutil.copyfile(
        stage1 / "results/experiments/post-x5/stage-1/event_dictionary.json",
        receipt / "event_dictionary.json",
    )
    new = WORK / "2x4/rv64/a0.elf"
    original = stage1 / "build/cvw/x5-inputs/X5.elf"
    aa, bb = map(Elf, [new, original])
    require(
        aa.allocated() == bb.allocated() and aa.loads == bb.loads,
        "original loaded image differs",
    )
    decoder_scope = {}
    opcode_names = ["xqmac8", "xrequant", *NAMES, *sorted(LOADS), *sorted(STORES)]
    rows = []
    statuses = []
    for t in TILES:
        src = ROOT / "build/xqmac8" / t / "full-random_42/verification.json"
        require(
            read(src)["production_binary_sha256"] == digest(WORK / t / "rv64/a0.elf"),
            "seed-42 not bound to ELF",
        )
        shutil.copyfile(src, OUT / "receipts" / t / "software/seed-42.json")
        shutil.copyfile(
            WORK / t / "rv64/isa-audit.txt",
            OUT / "receipts" / t / "software/isa-audit.txt",
        )
        for b in BATCHES:
            w = WORK / t / b
            ind = read(w / "independent.json")
            ins = disassemble(w / "rv64/replay.elf")
            if b == "initial-a02":
                excerpts = [
                    subprocess.check_output(
                        [
                            ROOT / ".deps/xpack-riscv/bin/riscv-none-elf-objdump",
                            "-d",
                            "--disassemble=" + node,
                            w / "rv64/replay.elf",
                        ],
                        text=True,
                    )
                    for node in ("a0_node_04", "a0_node_23", "a0_node_58")
                ]
                (OUT / "receipts" / t / b / "linked-node-assembly.txt").write_text(
                    "\n".join(excerpts)
                )

            linked = sorted(
                {v["mnemonic"] for v in ins.values()} & (set(LOADS) | set(STORES))
            )
            require(
                set(linked) == {"xldpi", "xsbpi"},
                "multi-form postincrement buckets ambiguous in linked replay",
            )
            decoder_scope[f"{t}/{b}"] = dict(
                elf_sha256=ind["elf_sha256"], linked_postincrement_forms=linked
            )
            counts = {}
            with (w / "run1.pcs.csv").open() as stream:
                for r in csv.DictReader(stream):
                    event = int(r["event_id"])
                    if event % 2:
                        opcode = ins[int(r["pc"], 0)]["mnemonic"]
                        if opcode in opcode_names:
                            counts.setdefault(event // 2, Counter())[opcode] += int(
                                r["count"]
                            )
            for i, r in enumerate(ind["rows"]):
                c = counts[i]
                require(
                    c["xldpi"] == r["opcodes"]["xpostinc_load"]
                    and c["xsbpi"] == r["opcodes"]["xpostinc_store"],
                    "group counts differ",
                )
                rows.append(
                    dict(
                        requested=t,
                        batch=b,
                        node=r["node"],
                        **{k: c[k] for k in opcode_names},
                    )
                )
            statuses.append(
                dict(
                    id=f"{t}/{b}/rtl-a01",
                    state="PASS",
                    receipt=f"receipts/{t}/{b}/receipt.json",
                )
            )
    table(OUT / "per_opcode_retirements.csv", rows)
    write(OUT / "replay_static_postincrement.json", decoder_scope)
    mixed = OUT / "receipts/mixed/software"
    if mixed.is_dir():
        seed = ROOT / "build/xqmac8/mixed/full-random_42/verification.json"
        require(
            read(seed)["production_binary_sha256"]
            == digest(WORK / "mixed/rv64/a0.elf"),
            "mixed seed-42 ELF drift",
        )
        shutil.copyfile(seed, mixed / "seed-42.json")
        shutil.copyfile(WORK / "mixed/rv64/isa-audit.txt", mixed / "isa-audit.txt")
    repeat = WORK / "2x4/initial-a02/repeat-a01"
    base = WORK / "2x4/initial-a02/rtl-a01"
    key = read(base / "receipt.json")
    for k in [
        "events_sha256",
        "elf_sha256",
        "simulator_sha256",
        "independent_sha256",
        "windows_sha256",
    ]:
        require(
            read(repeat / "receipt.json")[k] == key[k],
            "representative deterministic repeat drift",
        )
    rep = OUT / "receipts/2x4/initial-repeat"
    rep.mkdir(exist_ok=True)
    for n in ["receipt.json", "events.json", "rtl.log"]:
        shutil.copyfile(repeat / n, rep / n)
    statuses.append(
        dict(
            id="2x4/initial-a02/repeat-a01",
            state="PASS",
            receipt="receipts/2x4/initial-repeat/receipt.json",
        )
    )
    if (WORK / "2x4/initial-a01/status.json").is_file():
        failed = read(WORK / "2x4/initial-a01/status.json")
        require(failed["state"] == "FAIL", "missing original failure")
        statuses.append(
            dict(
                id="2x4/initial-a01",
                state="FAIL",
                reason="The pointwise-only replay ELF contained no bank instruction. X5 static audit correctly rejected it before measurement. Added real depthwise node 8 as a checked control to every batch.",
            )
        )
    statuses.append(
        dict(
            id="1x1",
            state="SKIPPED",
            reason="Accepted X5 postincrement selection rejects an unblocked output channel.",
        )
    )
    for f in sorted((OUT / "full-rtl").glob("*/validation.json")):
        v = read(f)
        statuses.append(
            dict(
                id=f.parent.name,
                state=v["status"],
                supervisor_state=v["supervisor_status"],
                receipt=str(f.relative_to(OUT)),
            )
        )
    write(OUT / "run_index.json", statuses)
    record = dict(
        start_commit="0d947879305e94d10a9d38e1b6269173d3202de6",
        platform=platform.platform(),
        wally_revision=actual["wally_revision"],
        simulator_build=read(WORK / "soc/build.json")["version"],
        baseline_archived_elf=digest(original),
        baseline_regenerated_elf=digest(new),
        identical_loaded_sections_and_segments=True,
        verified_patched_rtl_sha256=copied,
        config_sha256=historical["config_sha256"],
        stage1_event_source_sha256=digest(ROOT / "tools/cvw/post_x5/events.svh"),
        model_sha256=digest(ROOT / "models/efficientnet-lite0-int8.tflite"),
        oracle_golden_sha256=digest(
            ROOT / "tests/compiler/fixtures/oracle-golden.json"
        ),
        reference_revision=read(ROOT / "tests/compiler/fixtures/oracle-golden.json")[
            "tflm_revision"
        ],
    )
    files = [
        p
        for d in [
            ROOT / "tools/cvw/post_x5/stage4",
            ROOT / "tools/cvw/post_x5/stage4_validation",
        ]
        for p in d.glob("*")
        if p.is_file()
    ]
    files += [
        ROOT / p
        for p in [
            "compiler/kernel_plan.py",
            "compiler/cli.py",
            "compiler/emit_cpp.py",
            "compiler/execution_plan.py",
            "compiler/xpostinc.py",
            "tests/compiler/test_x5_spatial4.py",
            "kernels/xpostinc/pointwise_spatial4.h",
            "tools/cvw/post_x5/events.svh",
        ]
    ]
    record["experimental_source_sha256"] = {
        str(p.relative_to(ROOT)): digest(p) for p in sorted(files)
    }
    write(OUT / "run_manifest.json", record)


if __name__ == "__main__":
    archive()
