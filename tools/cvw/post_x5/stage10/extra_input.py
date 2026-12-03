"""Build a correctness-only RTL contract for an independent reference input."""

import argparse
from collections import Counter
from pathlib import Path
import shutil
import subprocess

from compiler.execution_plan import ExecutionPlan
from tools.build_a0 import verify_build
from tools.custom_isa import spike_command
from tools.cvw.export_custom_inputs import linked_addresses
from tools.profile_compiler import load_capture, resolve_boundaries
from tools.xdwmac8.contract import NAMES as BANK
from tools.xpostinc.contract import LOADS, STORES

from .screen import ROOT, replay

CASES = {"random_42": 42, "random_deadbeef": 0xDEADBEEF}


def relink(generated, dest, seed):
    recorded = verify_build(generated, "rv64")
    original = ROOT / "tools/compiler/a0_target.cc"
    source = dest / "target.cc"
    text = original.read_text()
    replay.require(text.count("a0_fill_input(1);") == 1, "input seed site")
    source.write_text(text.replace("a0_fill_input(1);", f"a0_fill_input({seed}u);"))
    compile_cmd = next(cmd for cmd in recorded["commands"]
                       if "-c" in cmd and cmd[cmd.index("-c") + 1] == str(original))
    previous = compile_cmd[compile_cmd.index("-o") + 1]
    obj = str(dest / "target.o")
    replacements = {str(original): str(source), previous: obj}
    compile_cmd = [
        str(dest / "target.d") if part.endswith("/" + Path(previous).stem + ".d")
        else replacements.get(part, part) for part in compile_cmd
    ]
    link = [obj if part == previous else
            f"-Wl,-Map,{dest / 'target.map'}" if part.startswith("-Wl,-Map,") else part
            for part in recorded["commands"][-1]]
    link[link.index("-o") + 1] = str(dest / "X5.elf")
    for command in (compile_cmd, link):
        subprocess.run(command, check=True, cwd=ROOT)
    return [compile_cmd, link], recorded["binary_sha256"]


def build(generated, reference, case, dest):
    dest.mkdir(parents=True, exist_ok=False)
    commands, production_elf_sha256 = relink(generated, dest, CASES[case])
    golden = replay.read(ROOT / "tests/compiler/fixtures/oracle-golden.json")
    oracle_row = next(row for row in golden["cases"] if row["name"] == case)
    pointer = replay.read(ROOT / "build/compiler/oracle/latest.json")
    oracle_dir = ROOT / "build/compiler/oracle" / Path(pointer["capture"]).name / case
    for name, key in (("input.bin", "input_sha256"), ("output.bin", "output_sha256")):
        replay.require(replay.digest(oracle_dir / name) == oracle_row[key], f"{case} {name}")
    expected = (oracle_dir / "output.bin").read_bytes()
    shutil.copyfile(oracle_dir / "output.bin", dest / "expected-output.bin")
    plan = ExecutionPlan.from_json((generated / "execution_plan.json").read_text())
    elf = dest / "X5.elf"
    boundaries, config, instructions, symbols = resolve_boundaries(elf, plan)
    (dest / "regions.txt").write_text(config)
    for name in ("ordinary", "run1", "run2"):
        cmd = spike_command("X5", "ordinary" if name == "ordinary" else "profile")
        if name != "ordinary":
            cmd += [f"--profile-config={dest / 'regions.txt'}", f"--profile-output={dest / name}"]
        cmd += [str(elf)]
        result = subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=1800)
        (dest / (name + ".log")).write_text(result.stdout)
        replay.require(
            "X5 EfficientNet-Lite0 inference: PASS" in result.stdout.splitlines()
            and "output_hex=" + expected.hex() in result.stdout.splitlines(),
            f"{case} {name} output",
        )
        commands.append(list(map(str, cmd)))
    for suffix in (".events.csv", ".pcs.csv"):
        replay.require(
            replay.digest(dest / ("run1" + suffix)) == replay.digest(dest / ("run2" + suffix)),
            f"{case} Spike repeat differs",
        )
    invocation, units, _ = load_capture(dest / "run1", boundaries, instructions)
    returned, (address, proof) = linked_addresses(instructions, symbols, invocation["entry"])
    replay.require(returned == invocation["return_pc"], "linked root return")
    forms = Counter({name: 0 for name in ("xqmac8", "xrequant", *BANK, *LOADS, *STORES)})
    for pc, count in invocation["histogram"].items():
        insn = instructions[pc]
        if insn["length"] == 4 and insn["bits"] & 127 in (11, 43, 123):
            replay.require(insn["mnemonic"] in forms, "unexpected custom opcode")
            forms[insn["mnemonic"]] += count
    groups = {name: str(forms[name]) for name in ("xqmac8", "xrequant", *BANK)}
    groups.update(xpostinc_load=str(sum(forms[n] for n in LOADS)),
                  xpostinc_store=str(sum(forms[n] for n in STORES)))
    contract = replay.read(reference / "contract.json")
    replay.require(contract["X5"]["elf_sha256"] == production_elf_sha256,
                   "canonical companion export has a different ELF")
    identity = replay.digest(dest / "run1.pcs.csv")
    contract["expected_output_sha256"] = oracle_row["output_sha256"]
    parent_evidence = contract["X5"].pop("build_evidence_sha256")
    contract["X5"].update(
        checkpoint=f"{contract['X5']['checkpoint']}-{case}", capture_id=identity,
        elf_sha256=replay.digest(elf), entry=f"{invocation['entry']:x}",
        expected_instructions=str(invocation["total"]), output_address=f"{address:x}",
        output_address_instructions=proof, custom_instructions=groups,
    )
    contract["X5"]["return"] = f"{returned:x}"
    (dest / "units.txt").write_text(str(len(units)) + "\n" +
        "".join(f"{u['entry']:x} {u['return_pc']:x}\n" for u in units))
    replay.write(dest / "units.json", [
        {"entry": unit["entry"], "return_pc": unit["return_pc"], "instructions": unit["total"],
         "nodes": list(spec.nodes), "symbol": spec.symbol}
        for unit, spec in zip(units, plan.units, strict=True)
    ])
    replay.write(dest / "capture.json", {
        "capture_id": identity, "input_sha256": oracle_row["input_sha256"],
        "unit_map_sha256": replay.digest(dest / "units.txt"),
        "metadata_sha256": replay.digest(dest / "units.json"),
        "individual_custom_counts": dict(forms),
        "original_elf_sha256": production_elf_sha256,
        "original_build_evidence_sha256": parent_evidence,
        "harness_sha256": replay.digest(dest / "target.cc"),
        "case": case, "seed": CASES[case],
        "commands": commands,
    })
    replay.write(dest / "contract.json", contract)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("generated", type=Path)
    parser.add_argument("canonical_export", type=Path)
    parser.add_argument("case", choices=CASES)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    build(args.generated.resolve(), args.canonical_export.resolve(), args.case,
          args.destination.resolve())
