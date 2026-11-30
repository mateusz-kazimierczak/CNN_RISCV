"""Measure each kernel at M-stage commit and check every fixture on CV-Wally."""
import json
import re
import subprocess
import sys
from pathlib import Path

from build_soc import ROOT, WORK
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
from compiler.build_evidence import digest
from tools.cvw.xqmac8 import test as soc_tools

def measure(stage):
    directory = WORK / stage
    elf = directory / "replay/rv64/replay.elf"
    binary = directory / "soc/Vkernel_window_tb"
    fixtures = json.loads((directory / "replay/workload.json").read_text())["fixtures"]
    soc_tools.WORK = directory
    image, symbols = soc_tools.image(elf, 64)
    disassembly = subprocess.check_output([soc_tools.PREFIX + "objdump", "-d",
                                           "--disassemble=main", elf], text=True)
    returns = re.findall(r"\bjal\s+[0-9a-f]+ <replay_invoke>\n\s*([0-9a-f]+):", disassembly)
    if len(returns) != 1:
        raise ValueError("expected one caller return site")
    entries = list(dict.fromkeys(f["symbol"] for f in fixtures))
    command = [str(binary), f"+IMAGE={image}", f"+TOHOST={symbols['tohost']:x}",
               f"+RETURN={returns[0]}"]
    command += [f"+ENTRY{i}={symbols[name]:x}" for i, name in enumerate(entries)]
    log = directory / "measurement.log"
    with log.open("w") as stream:
        subprocess.run(command, stdout=stream, stderr=subprocess.STDOUT, check=True)
    output = log.read_text()
    if "compiler replay: PASS" not in output or "RTL_EXIT_PASS" not in output:
        raise ValueError("incomplete replay")
    checks = [json.loads(line) for line in output.splitlines() if line.startswith('{"fixture":')]
    windows = re.findall(r"^WINDOW slot=(\d+) cycles=(\d+) instructions=(\d+) qmac=(\d+) requant=(\d+)$", output, re.M)
    rows = []
    for index, (fixture, check, window) in enumerate(zip(fixtures, checks, windows, strict=True)):
        slot, cycles, instructions, qmac, requant = map(int, window)
        size = fixture["output"]["bytes"]
        if check != dict(fixture=index, status=0, guards=True, bytes_compared=size, first_difference=None):
            raise ValueError(f"fixture {index} failed output verification")
        if (entries[slot] != fixture["symbol"] or qmac != fixture.get("expected_xqmac8_instructions", 0)
                or requant != fixture.get("expected_xrequant_instructions", 0) or not 0 < instructions <= cycles):
            raise ValueError(f"fixture {index} failed window verification")
        elements = size if fixture["node"] is not None else 1
        rows.append(dict(fixture=fixture["id"], cycles=cycles, instructions=instructions,
                         xqmac8=qmac, xrequant=requant, outputs=elements, check=check,
                         cycles_per_output=cycles/elements, instructions_per_output=instructions/elements,
                         inputs_sha256=[x["sha256"] for x in fixture["inputs"]],
                         output_sha256=fixture["output"]["sha256"]))
    result = dict(stage=stage, elf_sha256=digest(elf), simulator_sha256=digest(binary),
                  log_sha256=digest(log), entry_pc={n:hex(symbols[n]) for n in entries},
                  return_pc=returns[0], rows=rows)
    (directory / "measurement.json").write_text(json.dumps(result, indent=2) + "\n")

if __name__ == "__main__":
    measure(sys.argv[1])
