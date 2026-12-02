"""Export or verify full-model artifacts using the accepted matched Stage 4 hardware runner."""

import argparse
import csv
import subprocess
import sys

from study import ROOT
from evidence import (
    NODES,
    RESULTS,
    STAGE4,
    WORK,
    compact,
    digest,
    identity,
    read,
    require,
    table,
    write,
)
from tools.cvw.post_x5.stage4_validation.export_full import export
from tools.cvw.post_x5.stage4_validation.verify_receipt import verify

PROJECT = WORK / "full"
STAGE1 = ROOT / "results/experiments/post-x5/stage-1/receipts/X5"
S0 = STAGE4 / "full-rtl/local-mixed-a01"
S0_ATTEMPT = "mixed-s0-a01"


def validate(attempt, label):
    source = PROJECT / "attempts" / attempt
    var = "mixed" if label == "S0" else label
    v = verify(source, STAGE1, PROJECT / "inputs" / var, variant=var, local=True)
    original = read(S0 / "validation.json")
    require(
        v["simulator_sha256"] == original["simulator_sha256"], "full simulator mismatch"
    )
    events = source / "runs/events.json"
    if label == "S0":
        require(
            events.read_bytes() == (S0 / "runs/events.json").read_bytes(),
            "mixed baseline mismatch",
        )
    elif "repeat" in attempt:
        require(
            events.read_bytes()
            == (PROJECT / "attempts" / f"{label}-a01/runs/events.json").read_bytes(),
            "repeat counters disagree",
        )
    write(source / "validation.json", v)
    compact(
        source,
        RESULTS / "full-rtl" / attempt,
        [
            "validation.json",
            "status.json",
            *[
                "runs/" + f
                for f in (
                    "run.json",
                    "events.json",
                    "metrics.json",
                    "custom-metrics.json",
                    "bank-metrics.json",
                    "output.bin",
                    "simulation.log",
                )
            ],
            *[
                "inputs/" + f
                for f in ("units.txt", "units.json", "capture.json", "contract.json")
            ],
        ],
    )
    return v


def software(label):
    fp = WORK / label
    for control in ("S0",):
        for file in (
            "kernel_plan.json",
            "memory_plan.json",
            "prepared_ir.json",
            "constants.cc",
        ):
            require(
                digest(fp / file) == digest(WORK / control / file),
                "software control changed",
            )
    dest = RESULTS / "software" / label
    compact(
        fp,
        dest,
        [
            "manifest.json",
            "verification.json",
            "full-summary/units.csv",
            "rv64/build.json",
            "rv64/isa-audit.txt",
            "rv64/a0.map",
            "rv64/sections.txt",
            "native/differential.json",
            "capture/differential.json",
            "sanitized/differential.json",
        ],
    )
    s = read(fp / "full-summary/summary.json")
    cap = fp / "full-profiles" / s["capture_id"]
    require(
        digest(cap / "manifest.json") == s["capture_id"]
        and s["elf_sha256"] == digest(fp / "rv64/a0.elf"),
        "full capture identity mismatch",
    )
    compact(
        cap,
        dest / "spike",
        [
            "manifest.json",
            "ordinary-output.txt",
            "ordinary-stderr.txt",
            "run1-output.txt",
            "run2-output.txt",
            "run1.events.csv",
            "run2.events.csv",
            "run1.pcs.csv",
            "run2.pcs.csv",
            "input.bin",
            "expected-output.bin",
            "regions.txt",
        ],
    )
    for suffix in ["pcs.csv", "events.csv"]:
        require(
            digest(cap / ("run1." + suffix)) == digest(cap / ("run2." + suffix)),
            "full Spike mismatch",
        )
    write(dest / "elf-identity.json", identity(fp / "rv64/a0.elf"))
    if label != "S0":
        compact(
            ROOT / "build/xqmac8" / label / "full-random_42",
            dest / "seed42",
            ["verification.json", "stdout.txt"],
        )
    return s


def collect(labels):
    rows, unit_rows = [], []
    for arg in labels:
        label, attempt = arg.split("=")
        v = validate(attempt, label)
        s = software(label)
        fp = WORK / label
        root = PROJECT / "attempts" / attempt
        e = read(root / "runs/events.json")
        total = e["total"]
        original = read(S0 / "runs/events.json")["total"]
        require(
            s["capture_id"] == v["capture_id"]
            and total["instructions"] == int(s["inference"]["instructions"]["value"]),
            "full software or count mismatch",
        )
        size = read(fp / "rv64/build.json")["section_sizes"]
        slots = list(csv.DictReader((fp / "full-summary/units.csv").open()))
        require([int(row["original_nodes"]) for row in slots] == list(range(64)), "full unit order")
        for u, counts, m in zip(
            read(root / "inputs/units.json"), e["units"], slots, strict=True
        ):
            (n,) = u["nodes"]
            require(
                n == int(m["original_nodes"])
                and counts["instructions"] == int(m["instructions"]),
                "unit join mismatch",
            )
            unit_rows.append(
                dict(
                    schedule=label,
                    attempt=attempt,
                    node=n,
                    symbol=u["symbol"],
                    logical_macs=int(m["logical_macs"]),
                    loads=int(m["load"]),
                    stores=int(m["store"]),
                    **counts,
                )
            )
        cycles = total["cycles"]
        i = total["instructions"]
        ref = original["cycles"]
        mix = s["inference"]["mix"]
        rows.append(
            dict(
                schedule=label,
                attempt=attempt,
                status="PASS",
                **total,
                logical_macs=int(s["inference"]["logical_macs"]["value"]),
                pointwise_cycles=sum(e["units"][n]["cycles"] for n in NODES),
                pointwise_load_use=sum(e["units"][n]["load_use"] for n in NODES),
                loads=int(mix["load"]["value"]),
                stores=int(mix["store"]["value"]),
                memory_instructions=int(s["inference"]["memory_instructions"]["value"]),
                **{
                    k: value
                    for k, value in v["verified_custom_counts"].items()
                    if k not in total
                },
                cpi=cycles / i,
                saved_cycles_vs_mixed=ref - cycles,
                reduction_vs_mixed=1 - cycles / ref,
                speedup_vs_mixed=ref / cycles,
                mpki=(total["d_read_fills"] + total["d_write_fills"]) * 1000 / i,
                text_bytes=size[".text"],
                rodata_bytes=size[".rodata"],
                bss_bytes=size[".bss"],
                elf_sha256=s["elf_sha256"],
                simulator_sha256=v["simulator_sha256"],
                spike_capture_id=v["capture_id"],
                events_sha256=v["events_sha256"],
            )
        )
    table(RESULTS / "full_model_comparison.csv", rows)
    table(RESULTS / "full_model_operator_counters.csv", unit_rows)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=["export", "measure", "collect", "software"])
    p.add_argument("names", nargs="+")
    a = p.parse_args()
    if a.action == "collect":
        collect(a.names)
    elif a.action == "software":
        for label in a.names:
            software(label)
    elif a.action == "export":
        for label in a.names:
            export(WORK / label, PROJECT / "inputs" / label)
    else:
        label, attempt = a.names
        require(
            (RESULTS / "replay_selection.json").is_file(),
            "freeze selection before full RTL",
        )
        subprocess.run(
            [
                sys.executable,
                ROOT / "tools/cvw/post_x5/stage4_validation/run_full.py",
                PROJECT,
                label,
                attempt,
                "--local-build",
            ],
            check=True,
        )
        validate(attempt, label)


if __name__ == "__main__":
    main()
