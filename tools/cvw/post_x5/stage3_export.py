"""Recover the three ablation ELFs and their dynamic operator maps from frozen captures."""

import argparse
from collections import Counter
import json
from pathlib import Path
import shutil

from compiler.build_evidence import artifact_path, digest, local_file
from tools.cvw.export_custom_inputs import linked_addresses, signed, verify_capture
from tools.cvw.run import loaded_bytes, write_json
from tools.xdwmac8.contract import NAMES as BANK
from tools.xpostinc.contract import LOADS, STORES


D1_CAPTURE = "7842871e8857a37f817e42cf1f3c24fcdc26ce2e114a07d0c133eedc135bbff7"
D1_ELF = "cccf970c048fb6b61653c81dd6d36d4dbe59923c20c4234fd6cd3cfde46f4ec7"
LABELS = {"X3": ("X3-selected", "postinc"), "D1": ("D1", "postinc"), "X4": ("X4", "dwmac")}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def export(repo, output):
    output.mkdir(parents=True, exist_ok=False)
    audit, contracts = {}, {"schema_version": 1}
    for label, (checkpoint, family) in LABELS.items():
        base = output / label
        base.mkdir()
        summary = json.loads((repo / f"results/profiling/{checkpoint}/summary.json").read_text())
        hardware = "X3" if label == "D1" else label
        historical = json.loads((repo / f"tools/cvw/{family}_workloads.json").read_text())
        capture = repo / "build/profiling/compiler" / summary["capture_id"]
        m, ev, _, plan, insns, syms, root, units, _ = verify_capture(capture)
        snapshot = capture / "build_evidence"
        elf = local_file(snapshot, ev["files"][ev["build"]["binary"]]["blob"])
        require(m["checkpoint"] == checkpoint and plan.configuration == hardware, "unexpected software or ISA")
        require(digest(elf) == summary["elf_sha256"] and root["total"] == int(summary["inference"]["instructions"]["value"]), "summary identity")
        require(digest(capture / "expected-output.bin") == historical["expected_output_sha256"], "canonical output")
        if label == "D1":
            require(capture.name == D1_CAPTURE and digest(elf) == D1_ELF and root["total"] == 389566544, "historical D1 identity")
        returned, (address, proof) = linked_addresses(insns, syms, root["entry"])
        require(root["return_pc"] == returned, "Spike invocation return differs from linked JAL")
        for idx, key in enumerate(("auipc", "addi")):
            require(loaded_bytes(elf, int(proof["pc"], 16) + idx*4, 4) == int(proof[key], 16).to_bytes(4, "little"), "linked output-pointer encoding")
        exact = Counter()
        for pc, n in root["histogram"].items():
            ins = insns[pc]
            if ins["length"] == 4 and ins["bits"] & 127 in (0x0b, 0x2b, 0x7b, 0x5b):
                name = ins["mnemonic"]
                require(name in ("xqmac8", "xrequant", *LOADS, *STORES, *BANK), f"unrecognized retired custom at {pc:x}")
                exact[name] += n
        counts = {k: str(exact[k]) for k in ("xqmac8", "xrequant")}
        counts.update(xpostinc_load=str(sum(exact[k] for k in LOADS)), xpostinc_store=str(sum(exact[k] for k in STORES)))
        if hardware == "X4":
            counts.update({k: str(exact[k]) for k in BANK})
        else:
            require(not any(exact[k] for k in BANK), "bank operation on X3")
        reference = historical[hardware]
        record = dict(checkpoint=checkpoint, extension=reference["extension"], capture_id=capture.name,
                      build_evidence_sha256=m["build_evidence_sha256"], elf_sha256=digest(elf),
                      entry=f"{root['entry']:x}", expected_instructions=str(root["total"]),
                      output_address=f"{address:x}", output_address_instructions=proof,
                      output_pointer_evidence=reference["output_pointer_evidence"], custom_instructions=counts,
                      pass_text=f"{hardware} EfficientNet-Lite0 inference: PASS")
        record["return"] = f"{returned:x}"
        if label != "D1":
            require(record == reference, f"{label} re-export differs from historical contract")
        record["hardware_configuration"] = hardware
        contracts[label] = record
        contracts["expected_output_sha256"] = historical["expected_output_sha256"]
        shutil.copyfile(elf, base / f"{label}.elf")
        shutil.copyfile(capture / "expected-output.bin", base / "expected-output.bin")
        table = []
        require(len(units) == len(summary["units"]), "unit count mismatch")
        for unit, row in zip(units, summary["units"]):
            call = unit["return_pc"] - 4
            bits = insns[call]["bits"]
            off = ((bits >> 31) << 20) | (bits & 0xff000) | (((bits >> 20) & 1) << 11) | (((bits >> 21) & 1023) << 1)
            require(bits & 0xfff == 0xef and call + signed(off, 21) == unit["entry"] and loaded_bytes(elf, call, 4) == bits.to_bytes(4, "little"), "unit call is not a proven linked JAL")
            require(unit["entry"] == next(s["address"] for s in syms if s["name"] == row["symbol"])
                    and unit["total"] == int(row["metrics"]["instructions"]["value"]), "unit identity")
            table.append(dict(symbol=row["symbol"], nodes=row["nodes"], implementation=row["implementation"],
                              entry=unit["entry"], return_pc=unit["return_pc"], call_pc=call,
                              call_encoding=f"{bits:08x}", spike_instructions=unit["total"]))
        (base / "units.txt").write_text(f"{len(table)}\n" + "".join(f"{r['entry']:x} {r['return_pc']:x}\n" for r in table))
        write_json(base / "units.json", table)
        generated = ev["generation"]
        kg = json.loads(artifact_path(snapshot / "manifest.json", ev, "kernel_plan.json").read_text())
        write_json(base / "kernel_plan.json", kg)
        audit[label] = dict(
            capture_id=capture.name, hardware=hardware, build_evidence_sha256=m["build_evidence_sha256"],
            model_sha256=m["model_sha256"], input=m["input"], expected_output_sha256=m["output_sha256"],
            boundary_policy=m["boundary_policy"], compiler=ev["build"]["compiler"],
            compiler_binary_sha256=ev["build"]["compiler_binary_sha256"], isa_audit=ev["build"]["isa_audit"],
            sections=ev["build"]["section_sizes"], generation_artifacts=generated["artifacts"],
            run_files={f:digest(capture / f) for f in ("ordinary-output.txt", "run1-output.txt", "run2-output.txt", "run1.pcs.csv", "run2.pcs.csv", "run1.events.csv", "run2.events.csv")},
            custom_mnemonics={k:exact[k] for k in ("xqmac8", "xrequant", *LOADS, *STORES, *BANK)},
            operator_map_sha256=digest(base / "units.txt"), original_build_commands=ev["build"]["commands"],
            original_spike_commands=m["commands"])
    require(len({r["input"]["sha256"] for r in audit.values()}) == 1, "input mismatch")
    write_json(output / "d1_contract.json", contracts)
    write_json(output / "capture_verification.json", audit)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive_repo", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    export(args.archive_repo.resolve(), args.output)
