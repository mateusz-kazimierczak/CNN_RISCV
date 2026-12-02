"""Reopen the three Spike captures, validate executable images, and reproduce their link maps."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from build import digest, read, require, save

ROOT = Path(__file__).resolve().parents[4]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
from tools.profile_compiler import verify_capture
from tools.profile_spike import Elf
from tools.xpostinc.contract import LOADS, STORES
from tools.xdwmac8.contract import NAMES as BANK
from tools.cvw.post_x5.stage3_report import loaded_segments
from full import INPUT_SHA, OUTPUT_SHA

FORMS = ("xqmac8", "xrequant", *LOADS, *STORES, *BANK)
BASE = ROOT / "results/experiments/post-x5"
OUT = BASE / "stage-7"


def rebuild_map(cap, evidence, target, dest):
    build = evidence["build"]
    cmd = list(build["commands"][-1])
    require(
        digest(Path(cmd[0])) == build["compiler_binary_sha256"], "compiler executable"
    )
    for i, arg in enumerate(cmd):
        if arg.endswith(".o"):
            matches = [
                r
                for k, r in evidence["files"].items()
                if arg.endswith("/" + k) and k in build["link_inputs_sha256"]
            ]
            require(len(matches) == 1, "archived object")
            cmd[i] = str(cap / "build_evidence" / matches[0]["blob"])
        elif arg.startswith("-Wl,-T,"):
            source = Path(arg.split(",", 2)[2])
            matches = [
                r
                for k, r in evidence["files"].items()
                if str(source).endswith("/" + k) and k.endswith("link.ld")
            ]
            if matches:
                cmd[i] = "-Wl,-T," + str(cap / "build_evidence" / matches[0]["blob"])
        elif arg.startswith("-Wl,-Map,"):
            cmd[i] = "-Wl,-Map," + str(dest / "relinked.map")
    require(cmd[-2] == "-o", "expected final linker output")
    cmd[-1] = str(dest / "relinked.elf")
    subprocess.run(cmd, check=True, capture_output=True)
    old, new = Elf(target), Elf(dest / "relinked.elf")
    require(
        old.allocated() == new.allocated() and old.loads == new.loads,
        "link map rebuild differs in allocated bytes or segments",
    )
    return dict(
        command=cmd,
        sha256=digest(dest / "relinked.map"),
        matching_allocated_sections_and_pt_load=True,
        rebuilt_elf_sha256=digest(dest / "relinked.elf"),
    )


def collect(archive, s4):
    out = {}
    for policy in ["B1", "original", "mixed"]:
        summary = (
            ROOT
            / "results/profiling"
            / ("B1-software" if policy == "B1" else "X5")
            / "summary.json"
        )
        if policy == "mixed":
            summary = BASE / "stage-4/receipts/mixed/software/full-summary-summary.json"
        s = read(summary)
        caproot = (
            s4 / "build/experiments/post-x5/stage-4/mixed/full-profiles"
            if policy == "mixed"
            else archive / "build/profiling/compiler"
        )
        cap = caproot / s["capture_id"]
        m, evidence, graph, plan, ins, syms, roi, units, residual = verify_capture(cap)
        elf = (
            cap
            / "build_evidence"
            / evidence["files"][evidence["build"]["binary"]]["blob"]
        )
        image = Elf(elf)
        require(
            digest(elf) == s["elf_sha256"]
            and m["input"]["sha256"] == INPUT_SHA
            and m["output_sha256"] == OUTPUT_SHA
            and roi["total"] == int(s["inference"]["instructions"]["value"]),
            "workload identity",
        )
        forms = Counter({k: 0 for k in FORMS})
        post_sites = Counter()
        for pc, inst in ins.items():
            if inst["length"] == 4 and inst["bits"] & 127 in (11, 43, 91, 123):
                require(inst["mnemonic"] in FORMS, "unclassified custom encoding")
                forms[inst["mnemonic"]] += roi["histogram"].get(pc, 0)
                if inst["mnemonic"] in (*LOADS, *STORES):
                    post_sites[inst["mnemonic"]] += 1
        require(
            set(post_sites) == (set() if policy == "B1" else {"xldpi", "xsbpi"}),
            "aggregate RTL post-increment buckets ambiguous",
        )
        work = ROOT / "build/experiments/post-x5/stage-7/link-maps" / policy
        work.mkdir(parents=True, exist_ok=True)
        map_info = rebuild_map(cap, evidence, elf, work)
        audit = subprocess.check_output(
            [
                sys.executable,
                ROOT / "tools/audit_isa_elf.py",
                elf,
                "--configuration",
                "B1" if policy == "B1" else "X5",
                "--readelf",
                ROOT / ".deps/xpack-riscv/bin/riscv-none-elf-readelf",
                "--objdump",
                ROOT / ".deps/xpack-riscv/bin/riscv-none-elf-objdump",
            ],
            text=True,
        )
        require("PASS" in audit, "ISA audit")
        linked = {
            k: {
                **{n: v for n, v in sec.items() if n != "bytes"},
                "content_sha256": sha256(sec["bytes"]).hexdigest(),
            }
            for k, sec in image.allocated().items()
        }
        out[policy] = dict(
            policy=policy,
            elf_sha256=digest(elf),
            allocated_sections=linked,
            pt_load=loaded_segments(elf),
            capture_id=cap.name,
            build_evidence_sha256=m["build_evidence_sha256"],
            summary_sha256=digest(summary),
            model_sha256=m["model_sha256"],
            input_sha256=INPUT_SHA,
            output_sha256=OUTPUT_SHA,
            compiler=evidence["build"]["compiler"],
            compiler_sha256=evidence["build"]["compiler_binary_sha256"],
            invocation_entry=roi["entry"],
            invocation_return=roi["return_pc"],
            instructions=roi["total"],
            custom_forms=dict(forms),
            linked_postincrement_sites=dict(post_sites),
            isa_screen=audit.splitlines(),
            memory_instructions=int(s["inference"]["memory_instructions"]["value"]),
            logical_macs=int(s["inference"]["logical_macs"]["value"]),
            footprint_bytes={
                k: int(s["footprint"][j]["value"])
                for k, j in [
                    ("text", "executable_code"),
                    ("rodata", "readonly"),
                    ("bss", "bss"),
                ]
            },
            repeat_pcs_sha256=digest(cap / "run1.pcs.csv"),
            repeat_events_sha256=digest(cap / "run1.events.csv"),
            link_map=map_info,
            units=[
                dict(
                    symbol=t["symbol"],
                    entry=u["entry"],
                    return_pc=u["return_pc"],
                    instructions=u["total"],
                    nodes=t["nodes"],
                    implementation=t["implementation"],
                )
                for u, t in zip(units, s["units"], strict=True)
            ],
        )
    save(OUT / "workloads.json", out)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive", type=Path)
    p.add_argument("stage4", type=Path)
    a = p.parse_args()
    collect(a.archive.resolve(), a.stage4.resolve())
