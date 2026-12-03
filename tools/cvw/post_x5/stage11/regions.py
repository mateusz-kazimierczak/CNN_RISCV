"""Resolve operator tensor regions against the exact scheduled ELF."""

import argparse
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[4]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("generated", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    root = args.generated
    elf = root / "rv64/a0.elf"
    cmd = [ROOT.parent / "arch_project/.deps/xpack-riscv/bin/riscv-none-elf-nm", "-S", elf]
    values = {}
    for line in subprocess.check_output(cmd, text=True).splitlines():
        if len(fields := line.split()) >= 3:
            values[fields[-1]] = int(fields[0], 16)
    arena = values["_ZN12_GLOBAL__N_1L5arenaE"]
    constants = values["a0_constants"]
    memory = json.loads((root / "memory_plan.json").read_text())
    graph = json.loads((root / "graph_ir.json").read_text())
    tensors = {item["tensor"]: item for item in memory["tensors"]}
    params = {item["node"]: item for item in memory["parameters"]}
    arena += max(64, memory["arena_alignment"])
    stack = ["stack", values["__stack_bottom"], values["__stack_top"]]
    output = {}
    for node in graph["nodes"]:
        index = node["index"]
        items = [(item["name"], item["tensor"]) for item in node["inputs"]
                 if item["tensor"] is not None]
        items += [("output", index) for index in node["outputs"]]
        spans = []
        for name, tensor in items:
            mem = tensors[tensor]
            base = constants if mem["section"] == ".rodata" else arena
            if mem["section"] in (".rodata", ".bss"):
                start = base + mem["offset"]
                spans.append([name, start, start + mem["size_bytes"]])
        if (p := params.get(index)) and p["offset"] is not None:
            spans.append(["descriptor_and_bias", constants + p["offset"],
                          constants + p["offset"] + p["size_bytes"]])
        spans += [["other_constants", constants, constants + memory["rodata_bytes"]],
                  ["other_arena", arena, arena + memory["arena_bytes"]], stack]
        output[str(index)] = spans
    args.output.write_text(json.dumps(output, indent=2) + "\n")


if __name__ == "__main__":
    main()
