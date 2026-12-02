"""Verify the original B1/X5 linked call map against their archived independent Spike profiles."""

import argparse
from pathlib import Path
import re
import subprocess
import sys
from build import digest, read, require, save

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from tools.cvw.run import loaded_bytes


def prepare(core, elf, objdump, dest):
    profile = (
        ROOT
        / "results/profiling"
        / ("B1-software" if core == "B1" else "X5")
        / "summary.json"
    )
    summary = read(profile)
    contract = (
        ROOT / "tools/cvw" / ("workloads.json" if core == "B1" else "x5_workloads.json")
    )
    workload = read(contract)[core]
    require(
        digest(elf) == workload["elf_sha256"] == summary["elf_sha256"]
        and summary["gates"]["repeat_histograms_identical"],
        "archived ELF and repeated Spike profile differ",
    )
    dis = subprocess.check_output(
        [objdump, "-d", "--disassemble=a0_invoke", elf], text=True
    )
    require(
        int(re.search(r"^([0-9a-f]+) <a0_invoke>:", dis, re.M)[1], 16)
        == int(workload["entry"], 16),
        "entry PC",
    )
    calls = re.findall(
        r"^\s*([0-9a-f]+):\s+([0-9a-f]{8})\s+jal\s+(?:ra,\s*)?([0-9a-f]+) <(a0_node_\d+)>",
        dis,
        re.M,
    )
    require(len(calls) == len(summary["units"]) == 64, "linked unit coverage")
    units = []
    for (pc, encoding, target, symbol), info in zip(calls, summary["units"]):
        word = int(encoding, 16)
        offset = (
            ((word >> 31) << 20)
            | (word & 0xFF000)
            | ((word >> 20 & 1) << 11)
            | ((word >> 21 & 1023) << 1)
        )
        signed = (offset ^ 1 << 20) - (1 << 20)
        require(
            int(pc, 16) + signed == int(target, 16)
            and word & 0xFFF == 0xEF
            and loaded_bytes(elf, int(pc, 16), 4) == word.to_bytes(4, "little")
            and info["symbol"] == symbol,
            f"wrong JAL encoding {symbol}",
        )
        units.append(
            dict(
                nodes=info["nodes"],
                symbol=symbol,
                entry=int(target, 16),
                return_pc=int(pc, 16) + 4,
                instructions=int(info["metrics"]["instructions"]["value"]),
                implementation=info["implementation"],
            )
        )
    dest.mkdir(parents=True, exist_ok=False)
    save(dest / "units.json", units)
    (dest / "units.txt").write_text(
        "64\n" + "".join(f"{u['entry']:x} {u['return_pc']:x}\n" for u in units)
    )
    save(
        dest / "capture.json",
        dict(
            input_sha256=summary["input"]["sha256"],
            capture_id=summary["capture_id"],
            unit_map_sha256=digest(dest / "units.txt"),
            metadata_sha256=digest(dest / "units.json"),
            summary_sha256=digest(profile),
            elf_sha256=digest(elf),
            contract_sha256=digest(contract),
        ),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("core", choices=["B1", "X5"])
    p.add_argument("elf", type=Path)
    p.add_argument("objdump")
    p.add_argument("out", type=Path)
    a = p.parse_args()
    prepare(a.core, a.elf, a.objdump, a.out)
