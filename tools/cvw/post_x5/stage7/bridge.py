"""Run one reviewed integration cell, binding the export to its accepted zero-latency measurement."""

import argparse
from pathlib import Path
import re
import time

from build import digest, read, require, save
from full import execute, INPUT_SHA, OUTPUT_SHA


def run(args):
    private = args.project.resolve()
    hardware = args.qualified_project.resolve()
    require(private != hardware, "integration requires its own attempt namespace")
    require(
        re.fullmatch(r"[A-Za-z0-9_-]+", args.attempt)
        and re.fullmatch(r"[A-Za-z0-9_-]+", args.policy),
        "invalid attempt or policy label",
    )
    contract = read(args.export / "contract.json")
    workload = contract["X5"]
    capture = read(args.export / "capture.json")
    zero = read(args.zero / "run.json")
    anchor = read(args.zero / "events.json")
    hw = read(
        hardware / "builds" / f"X5-k{args.capacity}-l0" / "overlay/integration.json"
    )
    require(
        zero["status"] == "PASS"
        and digest(args.zero / "output.bin")
        == zero["output_sha256"]
        == contract["expected_output_sha256"]
        == OUTPUT_SHA
        and (args.zero / "output.bin").read_bytes()
        == (args.export / "expected-output.bin").read_bytes()
        and digest(args.zero / "events.json") == zero["events_sha256"]
        and zero["output_bytes_compared"] == 1000,
        "zero anchor output or raw events",
    )
    require(
        digest(args.export / "X5.elf")
        == workload["elf_sha256"]
        == zero["elf_sha256"]
        == args.elf_sha256
        and zero["workload"] == workload
        and zero["contract_sha256"] == digest(args.export / "contract.json")
        and capture["capture_id"] == workload["capture_id"] == args.capture_id
        and capture["input_sha256"] == INPUT_SHA
        and digest(args.export / "units.txt")
        == capture["unit_map_sha256"]
        == zero["profile_units_sha256"]
        and digest(args.export / "units.json") == capture["metadata_sha256"],
        "bridge software differs from matched anchor",
    )
    require(
        zero["integration"]["config_sha256"] == hw["config_sha256"]
        and zero["integration"]["wally_revision"] == hw["wally_revision"]
        and all(
            zero["integration"]["files_sha256"].get(k) == v
            for k, v in hw["files_sha256"].items()
            if k.startswith("src/") and k != "src/uncore/ram_ahb.sv"
        )
        and anchor["geometry"]["ram_latency"] == 0
        and anchor["geometry"]["d_sets"] == args.capacity * 4
        and len(anchor["units"]) == 64
        and int(workload["expected_instructions"]) == anchor["total"]["instructions"],
        "unmatched zero-anchor hardware or windows",
    )
    if args.delay:
        bridge0 = read(private / "attempts" / args.zero_attempt / "bridge.json")
        require(
            bridge0["status"] == "PASS"
            and bridge0["delay"] == 0
            and bridge0["zero_anchor_events_sha256"] == zero["events_sha256"]
            and bridge0["events_sha256"] == zero["events_sha256"]
            and bridge0["elf_sha256"] == args.elf_sha256,
            "fresh zero-delay bridge equivalence",
        )
    attempt = private / "attempts" / args.attempt
    if args.equivalence:
        observed, stock = args.equivalence
        reference = read(stock / "run.json")
        measured = read(observed / "run.json")
        measured_gate = read(observed.parent / "validation.json")
        require(
            measured_gate["status"]
            == measured["status"]
            == reference["status"]
            == "PASS"
            and measured["integration"] == hw
            and measured["elf_sha256"] == reference["elf_sha256"]
            and measured["profile_units_sha256"] == reference["profile_units_sha256"]
            and measured["events_sha256"]
            == reference["events_sha256"]
            == digest(observed / "events.json")
            == digest(stock / "events.json")
            and measured["output_sha256"]
            == digest(observed / "output.bin")
            == digest(stock / "output.bin")
            == OUTPUT_SHA
            and reference["integration"]["config_sha256"] == hw["config_sha256"]
            and reference["integration"]["files_sha256"]
            == zero["integration"]["files_sha256"],
            "no matched same-geometry Stage 7 control for zero reuse",
        )
        attempt.mkdir(parents=True, exist_ok=False)
        accepted = {
            "events_sha256": zero["events_sha256"],
            "cycles": anchor["total"]["cycles"],
        }
        save(
            attempt / "reuse.json",
            dict(
                upstream_run_sha256=digest(args.zero / "run.json"),
                exact_equivalence_control_events_sha256=measured["events_sha256"],
                upstream=str(args.zero),
                instrumented_control=str(observed),
                original_control=str(stock),
            ),
        )
    else:
        execute(
            private,
            args.policy,
            args.capacity,
            args.delay,
            args.attempt,
            args.proofs,
            args.export,
            hardware,
        )
        accepted = read(attempt / "validation.json")
        require(
            accepted["status"] == "PASS"
            and accepted["elf_sha256"] == args.elf_sha256
            and accepted["capture_id"] == args.capture_id,
            "incorrect completed bridge",
        )
        if args.delay == 0:
            require(
                (attempt / "runs/events.json").read_bytes()
                == (args.zero / "events.json").read_bytes(),
                "fresh zero-delay bridge changed complete raw event stream",
            )
    if args.repeat_of:
        repeat = private / "attempts" / args.repeat_of
        deadline = time.monotonic() + 12 * 3600
        while not (repeat / "bridge.json").is_file():
            state = repeat / "status.json"
            require(
                not state.exists() or read(state)["status"] != "FAIL",
                "nominal bridge failed",
            )
            require(
                time.monotonic() < deadline,
                "nominal bridge did not finish within 12 hours",
            )
            time.sleep(15)
        require(
            read(repeat / "bridge.json")["status"] == "PASS",
            "nominal bridge unqualified",
        )
        for f in [
            "events.json",
            "output.bin",
            "metrics.json",
            "custom-metrics.json",
            "bank-metrics.json",
        ]:
            require(
                (attempt / "runs" / f).read_bytes()
                == (repeat / "runs" / f).read_bytes(),
                "nonidentical bridge repeat",
            )
    summary = dict(
        status="PASS",
        attempt=args.attempt,
        policy=args.policy,
        capacity_kib=args.capacity,
        delay=args.delay,
        elf_sha256=args.elf_sha256,
        capture_id=args.capture_id,
        events_sha256=accepted["events_sha256"],
        cycles=accepted["cycles"],
        zero_anchor_events_sha256=zero["events_sha256"],
        zero_anchor_cycles=anchor["total"]["cycles"],
        zero_anchor_run_sha256=digest(args.zero / "run.json"),
        repeat_of=args.repeat_of,
        source="matched upstream zero" if args.equivalence else "fresh RTL",
    )
    save(attempt / "bridge.json", summary)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("project", type=Path)
    p.add_argument("qualified_project", type=Path)
    p.add_argument("proofs", type=Path)
    p.add_argument("export", type=Path)
    p.add_argument(
        "zero", type=Path, help="Accepted upstream exact ELF/geometry runs/ folder"
    )
    p.add_argument("policy")
    p.add_argument("capacity", type=int, choices=[8, 16, 32, 64])
    p.add_argument("delay", type=int, choices=[0, 5, 10, 20])
    p.add_argument("attempt")
    p.add_argument("--elf-sha256", required=True)
    p.add_argument("--capture-id", required=True)
    p.add_argument(
        "--zero-attempt",
        help="Fresh integration zero attempt name, required for positive delay",
    )
    p.add_argument(
        "--equivalence",
        nargs=2,
        type=Path,
        metavar=("STAGE7_CONTROL_RUNS", "STOCK_CONTROL_RUNS"),
        help="Reuse an exact upstream zero after proving the two control runs identical at this geometry",
    )
    p.add_argument("--repeat-of")
    a = p.parse_args()
    if a.equivalence and (a.delay or a.repeat_of):
        p.error("--equivalence applies only to a nominal zero cell")
    if a.delay and not a.zero_attempt:
        p.error("--zero-attempt is required for a positive-delay cell")
    run(a)
