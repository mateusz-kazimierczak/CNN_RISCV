"""Fetch and verify the scheduled latency bridge in a private integration handoff folder."""

import argparse
from collections import Counter
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from build import digest, read, require, save
from collect import csv_file
from fetch import archive
from verify import OUT, ROOT, GEOMETRY, check_events, verify_run
from full import INPUT_SHA, OUTPUT_SHA

sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
from tools.profile_compiler import verify_capture
from tools.xpostinc.contract import LOADS, STORES
from tools.xdwmac8.contract import NAMES as BANK

RUN_FILES = (
    "run.json",
    "events.json",
    "metrics.json",
    "custom-metrics.json",
    "bank-metrics.json",
    "output.bin",
    "simulation.log",
)
EXPORT_FILES = ("contract.json", "units.txt", "units.json", "capture.json")


def fetch(host, project, dest, names):
    files = {}
    for name in names:
        rel = "attempts/" + name
        files[rel + "/bridge.json"] = "receipts/" + name + "/bridge.json"
        if "-l0-" in name:
            files[rel + "/reuse.json"] = "receipts/" + name + "/reuse.json"
        else:
            for item in [
                "status.json",
                "validation.json",
                *["runs/" + f for f in RUN_FILES],
                *["inputs/" + f for f in EXPORT_FILES],
            ]:
                files[rel + "/" + item] = "receipts/" + name + "/" + item
    with archive(host, project, list(files)) as tar:
        for item in tar.getmembers():
            require(item.isfile() and item.name in files, "unexpected archive member")
            path = dest / files[item.name]
            path.parent.mkdir(parents=True, exist_ok=True)
            data = tar.extractfile(item).read()
            if path.exists():
                require(path.read_bytes() == data, "immutable bridge receipt changed")
            else:
                path.write_bytes(data)


def profile(stage6):
    source = stage6 / "full/inputs/layer"
    audit = read(source / "capture.json")
    contract = read(source / "contract.json")["X5"]
    cap = stage6 / "layer/full-profiles" / audit["capture_id"]
    m, evidence, _, _, ins, _, roi, units, _ = verify_capture(cap)
    require(
        digest(source / "X5.elf")
        == contract["elf_sha256"]
        == evidence["build"]["binary_sha256"]
        and contract["capture_id"] == audit["capture_id"] == cap.name
        and digest(source / "expected-output.bin") == OUTPUT_SHA
        and m["input"]["sha256"] == INPUT_SHA
        and len(units) == 64
        and roi["total"] == int(contract["expected_instructions"]),
        "scheduled software",
    )
    forms = Counter(dict.fromkeys(("xqmac8", "xrequant", *LOADS, *STORES, *BANK), 0))
    sites = Counter()
    for pc, i in ins.items():
        if i["length"] == 4 and i["bits"] & 127 in [11, 43, 91, 123]:
            require(i["mnemonic"] in forms, "unclassified scheduled opcode")
            forms[i["mnemonic"]] += roi["histogram"].get(pc, 0)
            if i["mnemonic"] in (*LOADS, *STORES):
                sites[i["mnemonic"]] += 1
    require(
        dict(forms) == audit["individual_custom_counts"]
        and set(sites) == {"xldpi", "xsbpi"},
        "scheduled opcode identity",
    )
    expected_units = read(source / "units.json")
    require(
        all(
            (u["entry"], u["return_pc"], u["total"])
            == (e["entry"], e["return_pc"], e["instructions"])
            for u, e in zip(units, expected_units, strict=True)
        ),
        "scheduled unit map",
    )
    return dict(
        checkpoint=contract,
        unit_map_sha256=digest(source / "units.txt"),
        elf_sha256=contract["elf_sha256"],
        capture_id=cap.name,
        instructions=roi["total"],
        input_sha256=INPUT_SHA,
        linked_postincrement_sites=dict(sites),
        custom_forms=dict(forms),
        units=expected_units,
    )


def frozen_profile(stage6):
    selected = read(stage6 / "schedule_selection.json")
    anchor = stage6 / "full-rtl/layer-a01"
    evidence = read(anchor / "validation.json")
    inputs = anchor / "inputs"
    cap = read(inputs / "capture.json")
    workload = read(inputs / "contract.json")["X5"]
    units = read(inputs / "units.json")
    require(
        selected["status"] == evidence["status"] == "PASS"
        and selected["choice"] == "layer"
        and selected["checkpoint"] == workload
        and cap["capture_id"] == evidence["capture_id"] == workload["capture_id"]
        and cap["individual_custom_counts"] == evidence["verified_custom_counts"]
        and digest(inputs / "units.json") == cap["metadata_sha256"]
        and digest(inputs / "units.txt") == cap["unit_map_sha256"]
        and len(units) == 64,
        "unmatched published Stage 6 choice or unit map",
    )
    return dict(
        checkpoint=workload,
        unit_map_sha256=digest(inputs / "units.txt"),
        elf_sha256=workload["elf_sha256"],
        capture_id=cap["capture_id"],
        input_sha256=cap["input_sha256"],
        instructions=int(workload["expected_instructions"]),
        linked_postincrement_sites=evidence["linked_postincrement_sites"],
        custom_forms=evidence["verified_custom_counts"],
        units=units,
    )


def verify(dest, stage6, zero16, zero64=None, *, archived=False, output=None):
    output = dest if output is None else output
    sw = frozen_profile(stage6) if archived else profile(stage6)
    zero_dirs = {16: zero16, 64: zero64}
    rows = []
    units = []
    repeats = []
    for cap in [16, 64]:
        if not zero_dirs[cap]:
            continue
        stock = zero_dirs[cap]
        ref = read(stock / "run.json")
        base = read(stock / "events.json")
        metric = read(stock / "metrics.json")
        custom = read(stock / "custom-metrics.json") | read(stock / "bank-metrics.json")
        require(
            ref["status"] == "PASS"
            and ref["simulator_sha256"] == ref["expected_simulator_sha256"]
            and ref["output_bytes_compared"]
            == len((stock / "output.bin").read_bytes())
            == 1000
            and ref["events_sha256"] == digest(stock / "events.json")
            and ref["workload"] == sw["checkpoint"]
            and ref["profile_units_sha256"] == sw["unit_map_sha256"]
            and ref["metrics"] == metric | {"custom_instructions": custom}
            and ref["workload"]["custom_instructions"] == custom
            and int(metric["instructions"])
            == base["total"]["instructions"]
            == sw["instructions"]
            and int(metric["cycles"]) == base["total"]["cycles"]
            and base["geometry"] == GEOMETRY | dict(d_sets=cap * 4, ram_latency=0)
            and len(base["units"]) == 64
            and "SUCCESS! All tests ran without failures."
            in (stock / "simulation.log").read_text()
            and ref["workload"]["pass_text"] in (stock / "simulation.log").read_text(),
            "invalid stock raw measurements",
        )
        check_events(base["total"])
        for event in base["units"]:
            check_events(event, whole_invocation=False)
        for path in sorted((dest / "receipts").glob(f"layer-k{cap}-l*")):
            b = read(path / "bridge.json")
            l = b["delay"]
            is_repeat = path.name == "layer-k64-l20-a02"
            require(
                l in (0, 5, 10, 20)
                and b["policy"] == "layer"
                and b["attempt"] == path.name
                and path.name == f"layer-k{cap}-l{l}-" + ("a02" if is_repeat else "a01")
                and b["repeat_of"] == ("layer-k64-l20-a01" if is_repeat else None)
                and b["source"] == ("fresh RTL" if l else "matched upstream zero")
                and b["status"] == "PASS"
                and b["capacity_kib"] == cap
                and b["capture_id"] == sw["capture_id"]
                and b["elf_sha256"] == sw["elf_sha256"] == ref["elf_sha256"]
                and b["zero_anchor_events_sha256"] == digest(stock / "events.json")
                and b["zero_anchor_run_sha256"] == digest(stock / "run.json")
                and ref["output_sha256"] == digest(stock / "output.bin") == OUTPUT_SHA,
                "upstream bridge anchor",
            )
            if l:
                validated, events, _ = verify_run(path, {"layer": sw})
                require(
                    b["events_sha256"] == validated["events_sha256"]
                    and validated["cycles"] == b["cycles"]
                    and validated["attempt"] == path.name
                    and (
                        validated["policy"],
                        validated["capacity_kib"],
                        validated["delay"],
                    )
                    == ("layer", cap, l),
                    "bridge result identity",
                )
                waits = validated["ram_wait_edges"]
                strobes = validated["write_strobe_bytes"]
            else:
                reuse = read(path / "reuse.json")
                require(
                    reuse["upstream_run_sha256"] == digest(stock / "run.json")
                    and reuse["exact_equivalence_control_events_sha256"]
                    == digest(
                        OUT / "receipts" / f"mixed-k{cap}-l0-a01" / "runs/events.json"
                    )
                    and b["events_sha256"] == digest(stock / "events.json")
                    and b["cycles"] == base["total"]["cycles"],
                    "zero anchor reuse",
                )
                events = base
                waits = None
                strobes = None
            if b["repeat_of"]:
                prev = dest / "receipts" / b["repeat_of"]
                require(
                    all(
                        (prev / "runs" / f).read_bytes()
                        == (path / "runs" / f).read_bytes()
                        for f in RUN_FILES
                        if f not in ["simulation.log", "run.json"]
                    ),
                    "scheduled repeat differs",
                )
                repeats.append(
                    dict(
                        attempt=path.name,
                        repeat_of=b["repeat_of"],
                        events_sha256=b["events_sha256"],
                        cycles=b["cycles"],
                    )
                )
                continue
            raw = events["total"]
            zero = base["total"]["cycles"]
            same = read(OUT / "receipts" / f"mixed-k{cap}-l{l}-a01" / "validation.json")
            rows.append(
                dict(
                    policy="Stage 6 layer",
                    dcache_kib=cap,
                    delay=l,
                    status="PASS",
                    source=b["source"],
                    elf_sha256=sw["elf_sha256"],
                    events_sha256=b["events_sha256"],
                    **raw,
                    ram_wait_edges=waits,
                    actual_write_strobe_bytes=strobes,
                    scheduled_zero_cycles=zero,
                    slowdown_vs_scheduled_zero=raw["cycles"] / zero,
                    frozen_mixed_cycles_same_hardware_and_delay=same["cycles"],
                    cycles_saved_vs_frozen_mixed=same["cycles"] - raw["cycles"],
                    speedup_vs_frozen_mixed=same["cycles"] / raw["cycles"],
                    reduction_vs_frozen_mixed=1 - raw["cycles"] / same["cycles"],
                )
            )
            for u, e in zip(sw["units"], events["units"], strict=True):
                require(
                    e["instructions"] == u["instructions"], "scheduled unit retirements"
                )
                units.append(
                    dict(
                        policy="Stage 6 layer",
                        dcache_kib=cap,
                        delay=l,
                        symbol=u["symbol"],
                        **e,
                    )
                )
    rows.sort(key=lambda r: (r["dcache_kib"], r["delay"]))
    csv_file(output / "scheduled_latency.csv", rows)
    csv_file(output / "scheduled_latency_operators.csv", units)
    status = "PASS" if len(rows) == 8 and len(repeats) == 1 else "PARTIAL"
    save(
        output / "bridge_manifest.json",
        dict(
            status=status,
            elf_sha256=sw["elf_sha256"],
            capture_id=sw["capture_id"],
            zero_input_sha256=INPUT_SHA,
            oracle_sha256=OUTPUT_SHA,
            matched_cells=len(rows),
            expected_cells=8,
            repeats=repeats,
            matched_unit_windows=len(units),
            policy="same scheduled mixed-policy ELF at 16 and 64 KiB on Stage 7 qualified memory; 0/5/10/20 wait per beat",
            zero_observer="stock zero receipts reused following complete observer equivalence at the same geometry; extra observer-only RAM waits and byte strobes absent at zero",
        ),
    )
    print(status, len(rows), len(repeats))
    return status


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="action", required=True)
    data = sub.add_parser("fetch")
    data.add_argument("host")
    data.add_argument("project")
    data.add_argument("dest", type=Path)
    data.add_argument("names", nargs="+")
    check = sub.add_parser("verify")
    check.add_argument("dest", type=Path)
    check.add_argument("stage6", type=Path)
    check.add_argument("zero16", type=Path)
    check.add_argument("--zero64", type=Path)
    public = sub.add_parser(
        "check-published",
        help="Check the bridge from committed Stage 6/7 evidence without private builds or WSL access",
    )
    public.add_argument("dest", type=Path)
    public.add_argument("--stage6", type=Path, default=OUT.parent / "stage-6")
    a = p.parse_args()
    if a.action == "fetch":
        fetch(a.host, a.project, a.dest, a.names)
    elif a.action == "check-published":
        zero64 = a.dest / "anchors/layer-k64/runs"
        with TemporaryDirectory() as temporary:
            regenerated = Path(temporary)
            status = verify(
                a.dest,
                a.stage6,
                a.dest / "anchors/layer-k16/runs",
                zero64 if zero64.exists() else None,
                archived=True,
                output=regenerated,
            )
            require(status == "PASS", "published bridge is incomplete")
            for filename in (
                "scheduled_latency.csv",
                "scheduled_latency_operators.csv",
                "bridge_manifest.json",
            ):
                require(
                    (regenerated / filename).read_bytes()
                    == (a.dest / filename).read_bytes(),
                    "published table or manifest differs from raw evidence: "
                    + filename,
                )
    else:
        verify(a.dest, a.stage6, a.zero16, a.zero64)
