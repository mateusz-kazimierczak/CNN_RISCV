"""Independently verify archived Stage 7 evidence without access to the execution host."""

from collections import Counter
import csv
from hashlib import sha256
import gzip
import io
import json
from pathlib import Path
import re
import sys
from build import digest, read, require, save
from full import INPUT_SHA, OUTPUT_SHA

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from tools.cvw.post_x5.stage1 import GEOMETRY, check_events

OUT = ROOT / "results/experiments/post-x5/stage-7"
HIST = OUT.parent
CASES = ("cache-cold", "cache-warm", "cache-independent", "eviction")


def verify_fixture_set(core, cap, delay, evidence=None):
    evidence = OUT if evidence is None else evidence
    name = f"{core}-k{cap}-l{delay}"
    root = evidence / "fixtures" / name
    h = evidence / "hardware" / name
    build = read(h / "build.json")
    integration = read(h / "integration.json")
    require(
        build["status"] == "PASS"
        and digest(h / "integration.json") == build["integration_sha256"]
        and integration["stage7_configured_ram_latency"] == delay,
        "hardware receipt",
    )
    ref = (
        HIST / "stage-1/receipts" / core / "run.json"
        if cap == 16
        else HIST / f"stage-2/receipts/X5-d{cap}k-w4-l64/runs/run.json"
    )
    original = read(ref)["integration"]
    require(
        digest(ref) == build["baseline_receipt_sha256"]
        and original["wally_revision"] == integration["wally_revision"]
        and original["testbench_sha256"] == integration["testbench_sha256"],
        "reference hardware differs",
    )
    config_rel = f"config/{integration['configuration']}/config.vh"
    for path, d in original["files_sha256"].items():
        if path not in [config_rel, "testbench/project_monitor.svh"]:
            require(integration["files_sha256"][path] == d, "unexpected RTL change")
    require(
        digest(h / "config.vh") == integration["config_sha256"],
        "generated configuration identity",
    )
    zero_config = evidence / "hardware" / f"{core}-k{cap}-l0" / "config.vh"
    require(
        digest(zero_config) == original["config_sha256"], "zero configuration changed"
    )
    native = "localparam RAM_LATENCY = 32'b0;"
    require(
        zero_config.read_text().count(native) == 1,
        "ambiguous default latency parameter",
    )
    expected = zero_config.read_text()
    if delay:
        expected = expected.replace(native, f"localparam RAM_LATENCY = 32'd{delay};")
    require(
        (h / "config.vh").read_text() == expected, "undeclared configuration change"
    )
    qual = read(root / "qualification.json")
    require(
        qual["status"] == "PASS" and qual["hardware"] == build, "qualification identity"
    )
    rows = []
    for case in CASES:
        src = root / case
        proof = read(src / "fixture.json")
        require(
            proof == qual["cases"][case]
            and proof["simulator_sha256"] == build["simulator_sha256"]
            and proof["status"] == "PASS"
            and proof["output_bytes_compared"] == 1000,
            "fixture receipt",
        )
        source = (
            (evidence / "fixture_sources")
            / (f"eviction-k{cap}.S" if case == "eviction" else case + ".S")
        )
        require(digest(source) == proof["source_sha256"], "fixture source")
        expected = bytes((i ^ 0x5A) & 255 for i in range(1000))
        require(
            (src / "output.bin").read_bytes() == expected
            and digest(src / "output.bin") == proof["output_sha256"],
            "fixture oracle",
        )
        events = read(src / "events.json")
        check_events(events["total"], directed=True)
        require(
            events["geometry"] == GEOMETRY | dict(d_sets=cap * 4, ram_latency=delay)
            and digest(src / "events.json") == proof["events_sha256"],
            "elaborated fixture geometry",
        )
        raw = gzip.decompress((src / "beats.csv.gz").read_bytes())
        require(sha256(raw).hexdigest() == proof["trace_sha256"], "raw trace hash")
        beats = list(csv.DictReader(io.StringIO(raw.decode())))
        require(
            len(beats) == proof["completed_beats"] and len(beats) % 8 == 0,
            "truncated burst",
        )
        sequence = []
        waits = Counter()
        for i, b in enumerate(beats):
            start, end = int(b["accept"]), int(b["complete"])
            require(i == 0 or start >= int(beats[i - 1]["complete"]), "overlap")
            wait = end - start - 1
            raw_hazard = (
                i > 0
                and beats[i - 1]["write"] == "1"
                and b["write"] == "0"
                and int(beats[i - 1]["complete"]) == start
            )
            require(
                wait == max(delay, int(raw_hazard)), f"RAM first response on beat {i}"
            )
            waits[wait] += 1
            j = i % 8
            line = int(beats[i - j]["address"], 16)
            require(
                b["htrans"] == str(2 + int(j > 0))
                and b["hsize"] == "3"
                and b["hburst"] == "5"
                and b["write"] == beats[i - j]["write"]
                and line % 64 == 0
                and int(b["address"], 16) == line + 8 * j,
                "AHB burst start, ordering or width",
            )
            if b["write"] == "1":
                require(
                    int(b["strobe"], 16) == 255, "unexpected masked cache writeback"
                )
            sequence.append(
                tuple(b[k] for k in ["address", "write", "htrans", "hburst", "hsize"])
                + (b["strobe"] if b["write"] == "1" else "", b["value"])
            )
        require(
            {str(k): v for k, v in waits.items()} == proof["wait_histogram"]
            and sha256(json.dumps(sequence).encode()).hexdigest()
            == proof["bus_sequence_sha256"],
            "trace summary",
        )
        if delay:
            zero = read(evidence / "fixtures" / f"{core}-k{cap}-l0" / case / "fixture.json")
            require(
                all(
                    zero[k] == proof[k]
                    for k in [
                        "bus_sequence_sha256",
                        "elf_sha256",
                        "source_sha256",
                        "output_sha256",
                        "read_beats",
                        "write_beats",
                    ]
                ),
                "delay changed fixture data",
            )
        log = (src / "simulation.log").read_text()
        match = re.findall(
            r"STAGE7 RAM wait_edges=(\d+) committed_write_strobe_bytes=(\d+)", log
        )
        require(
            "SUCCESS! All tests ran without failures." in log
            and len(match) == 1
            and "saved 1000 output bytes" in log,
            "unclean fixture exit",
        )
        total = events["total"]
        if case == "eviction":
            require(
                total["d_writebacks"] >= 1
                and total["ahb_write_beats"] == total["d_writebacks"] * 8
                and any(
                    b["write"] == "1"
                    and int(b["value"], 16) == 93
                    and any(
                        c["write"] == "0"
                        and c["address"] == b["address"]
                        and c["value"] == b["value"]
                        for c in beats[i + 1 :]
                    )
                    for i, b in enumerate(beats)
                ),
                "dirty writeback/reload absent",
            )
        rows.append(
            dict(
                core=core,
                dcache_kib=cap,
                delay=delay,
                fixture=case,
                fixture_elf_sha256=proof["elf_sha256"],
                fixture_whole_read_beats=proof["read_beats"],
                fixture_whole_write_beats=proof["write_beats"],
                fixture_whole_wait_histogram=json.dumps(waits, sort_keys=True),
                invoke_ram_wait_edges=int(match[0][0]),
                invoke_write_strobe_bytes=int(match[0][1]),
                **total,
            )
        )
    cold, warm, ind, _ = rows
    require(
        cold["d_read_fills"] == warm["d_read_fills"] + 1 == ind["d_read_fills"]
        and cold["ahb_read_beats"] - warm["ahb_read_beats"] == 8
        and cold["load_use"] == ind["load_use"] + 1
        and cold["cycles"] == ind["cycles"] + 1,
        "independent directed contrasts",
    )
    return rows


def verify_run(path, workloads, evidence=None, *, historical_zero=True):
    evidence = OUT if evidence is None else evidence
    row = read(path / "validation.json")
    policy, cap, delay = row["policy"], row["capacity_kib"], row["delay"]
    core = row["core"]
    sw = workloads[policy]
    hw = evidence / "hardware" / f"{core}-k{cap}-l{delay}"
    r = read(path / "runs/run.json")
    h = read(hw / "build.json")
    inputs = path / "inputs"
    contract = read(inputs / "contract.json")
    require(
        read(path / "status.json") == row
        and row["status"] == r["status"] == "PASS"
        and r["integration"] == read(hw / "integration.json")
        and row["simulator_sha256"]
        == r["expected_simulator_sha256"]
        == r["simulator_sha256"]
        == h["simulator_sha256"],
        "status or hardware identity",
    )
    require(
        sw["elf_sha256"]
        == r["elf_sha256"]
        == row["elf_sha256"]
        == contract[core]["elf_sha256"]
        and sw["capture_id"]
        == row["capture_id"]
        == read(inputs / "capture.json")["capture_id"]
        and sw["input_sha256"] == INPUT_SHA
        and contract[core] == r["workload"]
        and contract["expected_output_sha256"]
        == r["output_sha256"]
        == digest(path / "runs/output.bin")
        == OUTPUT_SHA
        and (path / "runs/output.bin").stat().st_size
        == r["output_bytes_compared"]
        == 1000
        and digest(inputs / "contract.json")
        == row["contract_sha256"]
        == r["contract_sha256"],
        "full workload identity",
    )
    metrics = read(path / "runs/metrics.json")
    events = read(path / "runs/events.json")
    total = events["total"]
    require(
        metrics["scope"]
        == "invocation M-stage entry commit inclusive to caller return-site commit exclusive"
        and int(metrics["instructions"])
        == total["instructions"]
        == sw["instructions"]
        == row["instructions"]
        and int(metrics["cycles"]) == total["cycles"] == row["cycles"]
        and all(r["metrics"][k] == v for k, v in metrics.items())
        and digest(path / "runs/events.json")
        == row["events_sha256"]
        == r["events_sha256"],
        "invocation evidence",
    )
    check_events(total)
    require(
        events["geometry"] == GEOMETRY | dict(d_sets=cap * 4, ram_latency=delay)
        and len(events["units"]) == 64,
        "geometry/units",
    )
    exported_units = read(inputs / "units.json")
    require(
        exported_units == sw["units"]
        and digest(inputs / "units.txt")
        == r["profile_units_sha256"]
        == row["unit_map_sha256"],
        "raw linked and Spike units",
    )
    require(
        (inputs / "units.txt").read_text()
        == "64\n"
        + "".join(f"{u['entry']:x} {u['return_pc']:x}\n" for u in exported_units),
        "unit map bytes",
    )
    for e, u in zip(events["units"], exported_units, strict=True):
        check_events(e, whole_invocation=False)
        require(e["instructions"] == u["instructions"], "unit Spike retirements")
    require(
        all(sum(r[k] for r in events["units"]) <= v for k, v in total.items()),
        "overlapping unit windows",
    )
    if core == "X5":
        counts = read(path / "runs/custom-metrics.json") | read(
            path / "runs/bank-metrics.json"
        )
        require(
            counts
            == contract[core]["custom_instructions"]
            == r["metrics"]["custom_instructions"],
            "custom/bank mismatches",
        )
        per = {
            k: int(counts[k])
            for k in counts
            if k not in ("xpostinc_load", "xpostinc_store")
        }
        for k in sw["custom_forms"]:
            per.setdefault(k, 0)
        require(
            set(sw["linked_postincrement_sites"]) == {"xldpi", "xsbpi"},
            "ambiguous forms",
        )
        per.update(
            xldpi=int(counts["xpostinc_load"]), xsbpi=int(counts["xpostinc_store"])
        )
        require(per == sw["custom_forms"], "exact custom forms")
    else:
        require(
            not any(sw["custom_forms"].values()), "unexpected B1 custom instructions"
        )
    lg = (path / "runs/simulation.log").read_text()
    m = re.findall(
        r"STAGE7 RAM wait_edges=(\d+) committed_write_strobe_bytes=(\d+)", lg
    )
    require(
        len(m) == 1
        and "SUCCESS! All tests ran without failures." in lg
        and contract[core]["pass_text"] in lg
        and (int(m[0][0]), int(m[0][1]))
        == (row["ram_wait_edges"], row["write_strobe_bytes"])
        and row["write_strobe_bytes"] == total["ahb_write_bytes"],
        "application, observer or byte-strobe evidence",
    )
    if historical_zero and cap == 16 and delay == 0:
        origin = (
            HIST / "stage-4/full-rtl/mixed-wsl-a01/runs"
            if policy == "mixed"
            else HIST / "stage-1/receipts" / core
        ) / "events.json"
        old = read(origin)
        require(
            old["total"] == total
            and old["geometry"] == events["geometry"]
            and (not old["units"] or old == events),
            "zero-delay historical mismatch",
        )
    return row, events, sw


if __name__ == "__main__":
    rows = [
        r
        for core, cap in [("B1", 16), ("X5", 16), ("X5", 64)]
        for d in [0, 5, 10, 20]
        for r in verify_fixture_set(core, cap, d)
    ]
    with (OUT / "fixture_timing.csv").open("w", newline="") as out:
        w = csv.DictWriter(out, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    workloads = read(OUT / "workloads.json")
    for path in sorted((OUT / "receipts").glob("*")):
        verify_run(path, workloads)
    print(
        "Verified", len(rows), "directed receipts plus available full-model receipts."
    )
