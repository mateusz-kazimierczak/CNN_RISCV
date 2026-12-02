"""Recompute integrated performance comparisons directly from the nominated RTL receipts."""

import argparse
import csv
from pathlib import Path

from tools.cvw.post_x5.stage1 import check_events

from .baselines import OUTPUT, ROOT, digest, read, require

SCOPE = (
    "invocation M-stage entry commit inclusive to caller return-site commit exclusive"
)
COUNTERS = (
    "cycles",
    "instructions",
    "load_use",
    "store_load_interlock",
    "d_read_fills",
    "d_write_fills",
    "d_writebacks",
    "d_cache_wait",
    "ifu_wait",
    "ahb_read_beats",
    "ahb_write_beats",
)


def receipt(relative, baseline):
    path = ROOT / relative
    run = read(path)
    directory = path.parent
    events = read(directory / "events.json")
    total = events["total"]
    workload = run["workload"]
    metrics = read(directory / "metrics.json")
    require(
        run["status"] == "PASS" and {k: run["metrics"][k] for k in metrics} == metrics,
        relative + " runner result",
    )
    require(run["elf_sha256"] == workload["elf_sha256"], relative + " ELF")
    require(
        run["integration"]["wally_revision"] == baseline["wally_revision"],
        relative + " Wally pin",
    )
    require(run["metrics"]["scope"] == SCOPE, relative + " measurement window")
    require(
        run["events_sha256"] == digest(directory / "events.json"),
        relative + " events digest",
    )
    require(
        run["simulator_sha256"] == run["expected_simulator_sha256"],
        relative + " simulator",
    )
    require(
        run["output_sha256"]
        == run["expected_output_sha256"]
        == baseline["output_sha256"]
        == digest(directory / "output.bin"),
        relative + " output digest",
    )
    require(
        run["output_bytes_compared"]
        == (directory / "output.bin").stat().st_size
        == 1000,
        relative + " output length",
    )
    require(
        int(metrics["instructions"])
        == total["instructions"]
        == int(workload["expected_instructions"])
        and int(metrics["cycles"]) == total["cycles"],
        relative + " metrics",
    )
    if "custom_instructions" in workload:
        forms = {
            **read(directory / "custom-metrics.json"),
            **read(directory / "bank-metrics.json"),
        }
        require(
            forms
            == workload["custom_instructions"]
            == run["metrics"]["custom_instructions"],
            relative + " custom forms",
        )
    check_events(total)
    for unit in events["units"]:
        check_events(unit, whole_invocation=False)
    require(
        all(sum(u[k] for u in events["units"]) <= v for k, v in total.items()),
        relative + " unit windows",
    )
    return run, events


def compare(description, baseline):
    a, b = [
        receipt(description[k], baseline)
        for k in ("reference_receipt", "candidate_receipt")
    ]
    ref, first = a
    candidate, second = b
    axis = description["axis"]
    require(
        axis in {"cache", "software", "delay", "combined", "B1-context"},
        "unknown comparison axis",
    )
    ref_hw = first["geometry"]
    hw = second["geometry"]
    for key in hw.keys() | ref_hw.keys():
        if key == "d_sets" and axis in {"cache", "combined", "B1-context"}:
            continue
        if key == "ram_latency" and axis == "delay":
            continue
        require(hw[key] == ref_hw[key], f"{description['name']} changed {key}")
    if axis in {"cache", "delay"}:
        require(
            ref["elf_sha256"] == candidate["elf_sha256"]
            and ref["workload"] == candidate["workload"],
            "same-ELF comparison has distinct contracts",
        )
        require(
            first["total"]["instructions"] == second["total"]["instructions"],
            "retirement mismatch",
        )
        if first["units"] and second["units"]:
            require(
                [r["instructions"] for r in first["units"]]
                == [r["instructions"] for r in second["units"]],
                "unit retirements mismatch",
            )
    if axis == "software":
        require(
            ref["integration"]["config_sha256"]
            == candidate["integration"]["config_sha256"],
            "software comparison changed hardware config",
        )
    if axis != "B1-context":
        require(
            ref["configuration"] == candidate["configuration"],
            "changed hardware family",
        )
    row = dict(**description)
    for role, (r, e) in (("reference", a), ("candidate", b)):
        geo = e["geometry"]
        row.update(
            {
                role + "_dcache_kib": geo["d_ways"]
                * geo["d_sets"]
                * geo["d_line_bytes"]
                // 1024,
                role + "_delay": geo["ram_latency"],
                role + "_elf_sha256": r["elf_sha256"],
                role + "_events_sha256": r["events_sha256"],
                role + "_cycles": e["total"]["cycles"],
                role + "_instructions": e["total"]["instructions"],
            }
        )
    for counter in COUNTERS:
        row[counter + "_saved"] = first["total"][counter] - second["total"][counter]
    row["cycle_reduction"] = 1 - row["candidate_cycles"] / row["reference_cycles"]
    row["cycle_speedup"] = row["reference_cycles"] / row["candidate_cycles"]
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pairs", type=Path, default=OUTPUT / "comparison_pairs.json")
    parser.add_argument(
        "--output", type=Path, default=OUTPUT / "matched_comparisons.csv"
    )
    args = parser.parse_args()
    descriptions = read(args.pairs)
    require(
        len({row["name"] for row in descriptions}) == len(descriptions),
        "duplicate comparison",
    )
    rows = [compare(row, read(OUTPUT / "baseline.json")) for row in descriptions]
    with args.output.open("w", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
