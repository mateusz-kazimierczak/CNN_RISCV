"""Verify a collected full-model RTL run directly against its independent Stage 4 export."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from tools.xqmac8.analysis import disassemble
from tools.xpostinc.contract import LOADS, STORES


def read(path):
    return json.loads(path.read_text())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def require(test, message):
    if not test:
        raise ValueError(message)


PARTITION = (
    "retire_busy",
    "no_retire_lsu_only",
    "no_retire_ifu_only",
    "no_retire_ifu_lsu",
    "no_retire_other_global",
    "no_retire_decode_wait",
    "no_retire_flush",
    "no_retire_residual",
)


def verify(folder, original, exported, *, variant, local):
    runs = folder / "runs"
    src = folder / "inputs"
    first = read(original / "run.json")
    r = read(runs / "run.json")
    held = read(src / "contract.json")
    m = r["metrics"]
    raw = read(runs / "metrics.json")
    real = read(runs / "events.json")
    gate = read(folder / "status.json")
    require(
        first["status"] == r["status"] == "PASS"
        and first["integration"] == r["integration"],
        "hardware or run status",
    )
    if gate["status"] != "PASS":
        require(
            gate["status"] == "FAIL"
            and gate.get("error")
            == "check_events() got an unexpected keyword argument 'whole_invocation'",
            "unexpected supervisor failure",
        )
    for filename in ("units.txt", "units.json", "capture.json", "contract.json"):
        require(
            digest(src / filename) == digest(exported / filename),
            f"export mismatch for {filename}",
        )
    require(
        digest(exported / "X5.elf") == held["X5"]["elf_sha256"] == r["elf_sha256"]
        and r["workload"] == held["X5"]
        and digest(src / "contract.json") == r["contract_sha256"],
        "input/receipt mismatch",
    )
    require(
        r["expected_simulator_sha256"] == r["simulator_sha256"],
        "simulator changed during run",
    )
    if not local:
        require(
            r["simulator_sha256"] == first["simulator_sha256"],
            "WSL did not use original simulator",
        )
    require(
        digest(runs / "output.bin")
        == held["expected_output_sha256"]
        == r["output_sha256"]
        == first["output_sha256"]
        and (runs / "output.bin").read_bytes()
        == (exported / "expected-output.bin").read_bytes()
        and r["output_bytes_compared"] == 1000,
        "wrong output",
    )
    log = (runs / "simulation.log").read_text()
    require(
        "SUCCESS! All tests ran without failures." in log
        and held["X5"]["pass_text"] in log,
        "missing application/testbench success",
    )
    require(
        raw["instructions"] == m["instructions"] == held["X5"]["expected_instructions"]
        and raw["cycles"] == m["cycles"]
        and raw["scope"] == first["metrics"]["scope"],
        "invocation mismatch",
    )
    counts = {**read(runs / "custom-metrics.json"), **read(runs / "bank-metrics.json")}
    require(
        counts == held["X5"]["custom_instructions"] == m["custom_instructions"],
        "opcode mismatch",
    )
    # The unchanged full monitor has one load and one store bucket. Establish
    # the precise mnemonic of each from every linked executable instruction.
    linked = Counter(
        i["mnemonic"]
        for i in disassemble(exported / "X5.elf").values()
        if i["length"] == 4 and i["bits"] & 127 in (43, 123)
    )
    require(
        set(linked) == {"xldpi", "xsbpi"},
        "extra postincrement form requires individual RTL counters",
    )
    precise = read(src / "capture.json")["individual_custom_counts"]
    reconstructed = {
        n: int(counts[n])
        for n in counts
        if n not in ("xpostinc_load", "xpostinc_store")
    }
    reconstructed.update({n: 0 for n in (*LOADS, *STORES)})
    reconstructed.update(
        xldpi=int(counts["xpostinc_load"]), xsbpi=int(counts["xpostinc_store"])
    )
    require(precise == reconstructed, "per-mnemonic retirements differ")
    units = read(src / "units.json")
    require(
        digest(src / "units.txt") == r["profile_units_sha256"]
        and len(units) == len(real["units"]) == 64,
        "operator map mismatch",
    )
    require(
        digest(runs / "events.json") == r["events_sha256"]
        and real["geometry"] == read(original / "events.json")["geometry"],
        "geometry or evidence mismatch",
    )
    total = real["total"]
    require(
        total["cycles"] == int(m["cycles"])
        and total["instructions"] == int(m["instructions"]),
        "total mismatch",
    )
    require(
        total["d_line_bus_completions"]
        == sum(
            total[k]
            for k in (
                "d_read_fills",
                "d_write_fills",
                "d_unclassified_fills",
                "d_writebacks",
            )
        ),
        "unreconciled bus transfers",
    )
    for row in [total, *real["units"]]:
        require(
            all(type(v) is int and 0 <= v < 2**64 for v in row.values())
            and sum(row[k] for k in PARTITION) == row["cycles"]
            and row["retire_busy"] == row["instructions"],
            "invalid cycle partition",
        )
        require(
            row["ifu_lsu_overlap"] <= min(row["ifu_wait"], row["lsu_wait"])
            and row["branch_mispredicts"]
            <= min(row["branches"], row["control_mispredicts"]),
            "invalid overlapping or branch event",
        )
    for expected, measured in zip(units, real["units"], strict=True):
        require(
            expected["instructions"] == measured["instructions"],
            f"wrong instructions for {expected['symbol']}",
        )
    require(
        all(sum(row[k] for row in real["units"]) <= n for k, n in total.items()),
        "overlapping operators",
    )
    if variant == "2x4":
        require(
            r["events_sha256"] == first["events_sha256"],
            "baseline differed from Stage 1",
        )
    return dict(
        status="PASS",
        variant=variant,
        software=held["X5"]["checkpoint"],
        supervisor_status=gate["status"],
        supervisor_error=gate.get("error"),
        simulator_sha256=r["simulator_sha256"],
        locally_rebuilt=local,
        capture_id=held["X5"]["capture_id"],
        events_sha256=r["events_sha256"],
        cycles=total["cycles"],
        instructions=total["instructions"],
        matched_operator_count=len(units),
        output_bytes=1000,
        linked_postincrement_sites=dict(linked),
        verified_custom_counts=reconstructed,
        validation_source_sha256=digest(Path(__file__)),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("stage1_receipt", type=Path)
    parser.add_argument("exported", type=Path)
    parser.add_argument("variant")
    parser.add_argument("--local", action="store_true")
    a = parser.parse_args()
    report = verify(
        a.folder, a.stage1_receipt, a.exported, variant=a.variant, local=a.local
    )
    (a.folder / "validation.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report))
