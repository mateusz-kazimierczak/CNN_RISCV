"""Export a verified Stage 4 full-model capture for the original X5 testbench."""

import argparse
from collections import Counter
import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from compiler.build_evidence import digest
from tools.cvw.export_custom_inputs import linked_addresses, signed, verify_capture
from tools.cvw.run import loaded_bytes, write_json
from tools.xdwmac8.contract import NAMES as BANK
from tools.xpostinc.contract import LOADS, STORES


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def export(generated, destination):
    reference = json.loads((ROOT / "tools/cvw/x5_workloads.json").read_text())
    summary = json.loads((generated / "full-summary/summary.json").read_text())
    software = json.loads((generated / "verification.json").read_text())
    capture = generated / "full-profiles" / summary["capture_id"]
    manifest, evidence, _, plan, insns, symbols, invocation, units, _ = verify_capture(
        capture
    )
    elf = generated / "rv64/a0.elf"
    require(
        manifest["configuration"] == plan.configuration == "X5", "software ISA mismatch"
    )
    require(manifest["checkpoint"] == summary["checkpoint"], "wrong profile")
    require(
        digest(elf)
        == summary["elf_sha256"]
        == software["elf_sha256"]
        == evidence["files"][evidence["build"]["binary"]]["sha256"],
        "wrong ELF",
    )
    require(
        manifest["input"]["sha256"]
        == "656c4935ee43649bf2d57b7b82e4394ea1c9a528b6c0c63148b8c787362d976b"
        and manifest["output_sha256"] == reference["expected_output_sha256"],
        "canonical I/O mismatch",
    )
    returned, (address, proof) = linked_addresses(insns, symbols, invocation["entry"])
    require(returned == invocation["return_pc"], "wrong return boundary")
    counts = Counter()
    for pc, n in invocation["histogram"].items():
        insn = insns[pc]
        if insn["length"] == 4 and insn["bits"] & 127 in (11, 43, 91, 123):
            name = insn["mnemonic"]
            require(
                name in (*BANK, *LOADS, *STORES, "xqmac8", "xrequant"),
                f"unknown custom instruction at {pc:x}",
            )
            counts[name] += n
    custom = {n: str(counts[n]) for n in ("xqmac8", "xrequant", *BANK)}
    custom["xpostinc_load"] = str(sum(counts[n] for n in LOADS))
    custom["xpostinc_store"] = str(sum(counts[n] for n in STORES))
    item = dict(
        checkpoint=manifest["checkpoint"],
        extension=reference["X5"]["extension"],
        capture_id=capture.name,
        build_evidence_sha256=manifest["build_evidence_sha256"],
        elf_sha256=digest(elf),
        entry=f"{invocation['entry']:x}",
        expected_instructions=str(invocation["total"]),
        output_address=f"{address:x}",
        output_address_instructions=proof,
        custom_instructions=custom,
        pass_text=reference["X5"]["pass_text"],
    )
    item["return"] = f"{returned:x}"
    entries = []
    for unit, info in zip(units, summary["units"], strict=True):
        caller = unit["return_pc"] - 4
        bits = insns[caller]["bits"]
        displacement = (
            (bits >> 31 << 20)
            | (bits & 0xFF000)
            | (bits >> 20 & 1) << 11
            | (bits >> 21 & 1023) << 1
        )
        require(
            bits & 0xFFF == 0xEF
            and caller + signed(displacement, 21) == unit["entry"]
            and loaded_bytes(elf, caller, 4) == bits.to_bytes(4, "little"),
            "ambiguous operator call",
        )
        require(
            unit["entry"]
            == next(s["address"] for s in symbols if s["name"] == info["symbol"])
            and unit["total"] == int(info["metrics"]["instructions"]["value"]),
            "unit identity mismatch",
        )
        entries.append(
            dict(
                nodes=info["nodes"],
                symbol=info["symbol"],
                entry=unit["entry"],
                return_pc=unit["return_pc"],
                instructions=unit["total"],
                implementation=info["implementation"],
            )
        )
    require(len(entries) == 64, "operator coverage changed")
    destination.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(elf, destination / "X5.elf")
    shutil.copyfile(
        capture / "expected-output.bin", destination / "expected-output.bin"
    )
    write_json(
        destination / "contract.json",
        dict(
            schema_version=1, expected_output_sha256=manifest["output_sha256"], X5=item
        ),
    )
    write_json(destination / "units.json", entries)
    (destination / "units.txt").write_text(
        f"{len(entries)}\n"
        + "".join(f"{u['entry']:x} {u['return_pc']:x}\n" for u in entries)
    )
    write_json(
        destination / "capture.json",
        dict(
            input_sha256=manifest["input"]["sha256"],
            capture_id=capture.name,
            unit_map_sha256=digest(destination / "units.txt"),
            metadata_sha256=digest(destination / "units.json"),
            individual_custom_counts={
                n: counts[n] for n in ("xqmac8", "xrequant", *LOADS, *STORES, *BANK)
            },
        ),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("generation", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    export(args.generation.resolve(), args.output.resolve())
