"""Independently review a newly qualified Stage 8 mapping and its published joins."""

import argparse
import csv
import json
import re
import subprocess
from collections import defaultdict
from decimal import Decimal as D
from pathlib import Path
from hashlib import sha256

from review_synthesis import check, digest, raw_hierarchy, read


POST = Path("results/experiments/post-x5")
GOLDEN = "6df1afb3691f347c05e8e671989c0c2121a6a295ec52a38b11c1422db03e070e"


def table(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def constraints(path):
    return [
        s.strip()
        for s in path.read_text().splitlines()
        if s.strip() and not s.lstrip().startswith("#")
    ]


def exclusive_area(report, parts, arrays, total):
    prefixes = [
        ("dut/ifu/bus.icache.icache", "I-cache"),
        ("dut/lsu/bus.dcache.dcache", "D-cache"),
        ("dut/ifu/bpred.bpred", "Branch predictor"),
        ("dut/ieu/dp/regf", "Integer register file"),
        ("dut/ieu/dp/xdwmac8gen.bank", "Depthwise bank module"),
        ("dut/ieu", "Integer execute and control plus MDU"),
        ("dut/mdu.mdu", "Integer execute and control plus MDU"),
    ]
    nodes = raw_hierarchy(report)
    local = defaultdict(D)
    for path, (_, area) in nodes.items():
        category = next(
            (c for p, c in prefixes if path == p or path.startswith(p + "/")),
            "Remaining logic",
        )
        local[category] += area
    published = {p["partition"]: D(p["area"]) for p in parts}
    check(
        set(local) == set(published) and sum(published.values()) == total,
        "partition sum",
    )
    max_diff = max(abs(local[k] - published[k]) for k in local)
    # Each local row contributes three quantities rounded to four decimal places.
    check(max_diff < D("0.01"), "exclusive local hierarchy membership")
    roots = {
        k: v[0]
        for k, v in nodes.items()
        if k.endswith(("/CacheTagMem", ".CacheDataMem"))
    }
    check(len(roots) == int(arrays["data_and_tag_subtrees"]) == 40, "array count")
    check(
        all(not k.startswith(j + "/") for k in roots for j in roots if k != j),
        "nested arrays",
    )
    check(
        sum(roots.values()) == D(arrays["data_and_tag_area"])
        and total - sum(roots.values()) == D(arrays["array_excluded_area"]),
        "array area",
    )
    return dict(
        exclusive_rows=len(nodes),
        exclusive_partition_max_abs_difference=str(max_diff),
        array_subtrees=len(roots),
        array_excluded_area=arrays["array_excluded_area"],
    )


def qualify(stage, archive, label):
    results = stage / POST / "stage-8"
    seal_file = results / "receipts" / (label + ".json")
    seal = read(seal_file)
    job = stage / "synth/results" / seal["job_id"]
    geo = label.rsplit("-", 1)[0]
    proof = read(results / "inputs" / (geo + ".json"))
    manifest, summary = read(job / "manifest.json"), read(job / "summary.json")
    mappings = [
        *table(results / "cache_synthesis.csv"),
        *table(results / "timing_sweep.csv"),
    ]
    matches = [r for r in mappings if r["job_id"] == seal["job_id"]]
    check(matches and all(r == matches[0] for r in matches), "ambiguous map")
    row = matches[0]
    check(seal["status"] == row["status"] == "PASS", "public qualification")
    check(
        seal["input_manifest_sha256"] == digest(job / "manifest.json")
        and seal["fetched_summary_sha256"] == digest(job / "summary.json"),
        "seal references",
    )
    for path, expected in seal["files_sha256"].items():
        check(digest(job / path) == expected, path)
    key = f"inputs/build/experiments/post-x5/stage-8/inputs/{geo}/"
    files = {
        k[len(key) :]: v["sha256"]
        for k, v in manifest["files"].items()
        if k.startswith(key)
    }
    check(
        files == proof["source_sha256"]
        and sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()
        == row["hardware_sha256"],
        "submitted source content",
    )
    for path, expected in files.items():
        check(digest(stage / key.removeprefix("inputs/") / path) == expected, path)
    check(
        manifest["config"]["configuration_sha256"]
        == row["config_sha256"]
        == proof["configuration_sha256"]
        and proof["hardware_sha256"] == row["hardware_sha256"],
        "configuration/hardware",
    )
    historical_manifest = (
        archive / "synth/results" / proof["accepted_base_job"] / "manifest.json"
    )
    check(
        digest(historical_manifest) == proof["base_manifest_sha256"],
        "historical constraints origin",
    )
    historical_setup = read(historical_manifest)["setup"]
    check(
        proof["setup"] == {**historical_setup, "scope": proof["setup"]["scope"]},
        "historical setup",
    )
    setup = dict(proof["setup"])
    setup["clock"] = dict(setup["clock"], period_ns=float(row["clock_ns"]))
    check(setup == manifest["setup"], "technology, constraints or tool drift")
    check(
        (job / "status/state").read_text().strip() == summary["state"] == "SUCCEEDED"
        and (job / "status/exit_code").read_text().strip() == "0",
        "map exit",
    )
    m = dict(
        line.split("\t")
        for line in (job / "reports/metrics.tsv").read_text().splitlines()
    )
    check(
        m["constraint_violations"]
        == row["electrical_timing_violations"]
        == m["blackbox_count"]
        == "0"
        and m["drc_checked"] == "1"
        and summary["unresolved_references"] == 0
        and m["cell_count"] == row["cell_count"],
        "strict mapping",
    )
    reload = job / "diagnostics/stage8-reload-a01"
    checkpoints = [
        l.split("\t")
        for l in (job / "reports/checkpoints.tsv").read_text().splitlines()
    ]
    (final,) = [c for c in checkpoints if c[0] == "20-final"]
    checkpoint = summary["checkpoints"][final[0]]
    check(
        checkpoint == dict(path=final[1], bytes=int(final[2]), sha256=final[3])
        and final[3] == row["final_ddc_sha256"] == seal["final_ddc_sha256"],
        "checkpoint identity",
    )
    check(
        (reload / "before.sha256").read_text().split()
        == [final[3], "../../" + final[1]]
        and (reload / "after.log").read_text().strip() == "../../" + final[1] + ": OK"
        and (reload / "exit_code").read_text().strip() == "0",
        "reload integrity",
    )
    log = (reload / "dc.log").read_text()
    check(
        "REVIEW_COMPLETE" in log.splitlines()
        and "read_ddc ../../checkpoints/20-final.ddc"
        in (reload / "scripts/run_dc.tcl").read_text(),
        "DDC reload",
    )
    check(
        "(VIOLATED)" not in (reload / "constraints.rpt").read_text()
        and "Number of Violating Paths: 0" in (reload / "qor.rpt").read_text(),
        "reload constraints",
    )
    sdc = constraints(reload / "reloaded.sdc")
    check(
        sdc == constraints(job / "outputs/mapped.sdc")
        and len(sdc) == int(row["sdc_commands"]),
        "SDC round trip",
    )
    old = constraints(
        archive / "synth/results" / proof["accepted_base_job"] / "outputs/mapped.sdc"
    )
    check(
        [s for s in sdc if not s.startswith("create_clock ")]
        == [s for s in old if not s.startswith("create_clock ")],
        "non-clock SDC control",
    )
    (clock,) = [s for s in sdc if s.startswith("create_clock ")]
    check(
        D(re.search(r"-period ([0-9.]+)", clock)[1]) == D(row["clock_ns"]),
        "applied period",
    )
    if D(row["clock_ns"]) == 25:
        check(sdc == old, "historical SDC control")
    timing = (reload / "timing_max.rpt").read_text()
    for tag, pattern in [
        ("arrival_ns", r"data arrival time\s+([0-9.]+)"),
        ("required_ns", r"data required time\s+([0-9.]+)"),
        ("reloaded_slack_ns", r"slack \(MET\)\s+([0-9.]+)"),
    ]:
        check(D(re.search(pattern, timing)[1]) == D(row[tag]), tag)
    for kind in ["startpoint", "endpoint"]:
        check(re.search(kind + r":\s*(\S+)", timing, re.I)[1] == row[kind], kind)
    check(
        D(row["slack_ns"]) == D(m["slack_ns"]) == D(str(seal["slack_ns"])) >= 0
        and abs(D(row["slack_ns"]) - D(row["reloaded_slack_ns"])) <= D("0.000001"),
        "closure slack",
    )
    report = reload / "area_hierarchy.rpt"
    area_text = report.read_text()
    check(
        "Design : wallypipelinedcorewrapper" in area_text
        and "Version: X-2025.06" in area_text
        and "saed32rvt_tt1p05v25c" in area_text,
        "mapped hierarchy scope",
    )
    total = D(re.search(r"^Total cell area:\s*([0-9.]+)", area_text, re.M)[1])
    check(
        total == D(m["area"]) == D(row["area"]) == D(str(seal["area"])), "reported area"
    )
    parts = [
        r
        for r in table(results / "area_breakdown.csv")
        if r["job_id"] == seal["job_id"]
    ]
    (array,) = [
        r
        for r in table(results / "array_exclusion.csv")
        if r["job_id"] == seal["job_id"]
    ]
    return dict(
        job_id=seal["job_id"],
        checkpoint_sha256=final[3],
        seal_sha256=digest(seal_file),
        checkpoint_integrity_evidence="CAD-side SHA-256 before and after final DDC reload",
        timing_model_warnings=summary["timing_model_warnings"],
        source_files_verified=len(files),
        sealed_reload_files_verified=len(seal["files_sha256"]),
        sdc_commands=len(sdc),
        cell_count=int(m["cell_count"]),
        area=str(total),
        slack_ns=m["slack_ns"],
        startpoint=row["startpoint"],
        endpoint=row["endpoint"],
        arrival_ns=row["arrival_ns"],
        required_ns=row["required_ns"],
        **exclusive_area(report, parts, array, total),
    )


def joins(stage, integration):
    data = integration / POST
    out = stage / POST / "stage-8"
    synth = table(out / "cache_synthesis.csv")
    hw = {(r["hardware"], int(r["dcache_kib"])): r for r in synth}
    rows = table(out / "performance_area.csv")
    factorial = read(data / "stage-5/selection.json")["all_cells"].values()
    frozen = {
        (c["tile"], c["capacity_kib"]): c
        for c in factorial
        if c["capacity_kib"] in (8, 16, 32, 64)
    }
    checks = []
    weighted = {}
    for r in rows:
        kib = int(r["dcache_kib"])
        cad = hw[r["hardware"], kib]
        proof = read(out / "inputs" / f'{r["hardware"]}-d{kib}k-w4-l64.json')
        file = data / r["rtl_receipt"]
        run, events = read(file), read(file.with_name("events.json"))
        counts = events["total"]
        check(
            digest(file) == r["rtl_receipt_sha256"]
            and digest(file.with_name("events.json")) == run["events_sha256"]
            and run["status"] == "PASS"
            and run["output_bytes_compared"]
            == file.with_name("output.bin").stat().st_size
            == 1000
            and digest(file.with_name("output.bin")) == run["output_sha256"] == GOLDEN,
            "simulation witness",
        )
        check(
            int(r["cycles"]) == counts["cycles"] == int(run["metrics"]["cycles"])
            and int(r["retired"])
            == counts["instructions"]
            == int(run["metrics"]["instructions"])
            and r["simulator_sha256"] == run["simulator_sha256"]
            and r["elf_sha256"] == run["elf_sha256"],
            "binary/counts",
        )
        geo = events["geometry"]
        check(
            geo == proof["geometry"]["elaborated"]
            and geo["d_ways"] * geo["d_sets"] * geo["d_line_bytes"] == kib * 1024
            and geo["ram_latency"] == int(r["added_ram_cycles"]) == 0
            and D(cad["clock_ns"]) == D(r["clock_ns"]) == 25,
            "observed geometry/clock",
        )
        check(
            run["integration"]["config_sha256"]
            == cad["config_sha256"]
            == proof["configuration_sha256"]
            and run["integration"]["wally_revision"] == proof["wally_revision"]
            and r["hardware_sha256"]
            == cad["hardware_sha256"]
            == proof["hardware_sha256"],
            "hardware/software identity",
        )
        for path, h in run["integration"]["files_sha256"].items():
            if path.startswith(("src/", "config/shared/")):
                check(
                    h == proof["source_sha256"][path], "simulated RTL vs mapped source"
                )
        key = r["policy"], kib
        if key in frozen:
            cell = frozen[key]
            check(
                cell["receipt_sha256"] == digest(file)
                and cell["elf_sha256"] == r["elf_sha256"]
                and cell["cycles"] == counts["cycles"],
                "Stage 5 source selection",
            )
        area = D(cad["area"]) if cad["status"] == "PASS" else None
        check(
            r["area_status"] == cad["status"]
            and r["synthesis_job"] == cad["job_id"]
            and (D(r["area"]) == area if area is not None else r["area"] == ""),
            "qualified area join",
        )
        check(key not in weighted, "duplicate software/geometry")
        weighted[key] = counts["cycles"], area
        checks.append(
            dict(
                policy=key[0],
                dcache_kib=kib,
                cycles=counts["cycles"],
                retired=counts["instructions"],
                job=cad["job_id"],
                rtl_receipt_sha256=digest(file),
                qualified=area is not None,
            )
        )
    check(
        len(frozen) == 12
        and set(frozen) | {("B1", 16), ("S4 mixed", 16), ("scheduled mixed", 16)}
        <= set(weighted),
        "factorial and schedules coverage",
    )
    frontier = []
    for r in rows:
        key = r["policy"], int(r["dcache_kib"])
        c, area = weighted[key]
        for ref, policy in [("X5", "2x4"), ("B1", "B1")]:
            c0, area0 = weighted[policy, 16]
            check(D(r["speedup_vs_" + ref]) == D(c0) / c, "cycle ratio")
            if area is None:
                check(
                    not (
                        r["area_ratio_vs_" + ref] or r["throughput_per_area_vs_" + ref]
                    ),
                    "unqualified normalization",
                )
            else:
                check(
                    D(r["area_ratio_vs_" + ref]) == area / area0
                    and abs(
                        D(r["throughput_per_area_vs_" + ref]) - c0 * area0 / (c * area)
                    )
                    < D("1e-24"),
                    "normalized useful throughput per mapped cell area",
                )
        if area is None:
            check(not r["pareto_among_qualified"], "unqualified frontier point")
        else:
            dominated = any(
                a is not None and c2 <= c and a <= area and (c2, a) != (c, area)
                for c2, a in weighted.values()
            )
            check(
                r["pareto_among_qualified"] == str(not dominated), "Pareto membership"
            )
            if not dominated:
                frontier.append(
                    dict(
                        policy=key[0],
                        dcache_kib=key[1],
                        cycles=c,
                        area=str(area),
                        throughput_per_area_vs_X5=r["throughput_per_area_vs_X5"],
                    )
                )
    cad = {
        r["job_id"]: r
        for r in [*synth, *table(out / "timing_sweep.csv")]
        if r["status"] == "PASS"
    }
    conditional = table(out / "conditional_timing.csv")
    expected = {
        (r["policy"], j["job_id"])
        for r in rows
        for j in cad.values()
        if j["hardware_sha256"] == r["hardware_sha256"]
    }
    check(
        len(expected) == len(conditional)
        and expected == {(r["policy"], r["job_id"]) for r in conditional},
        "conditional coverage",
    )
    best = min(
        D(j["clock_ns"])
        for j in cad.values()
        if j["hardware"] == "X4" and j["dcache_kib"] == "16"
    )
    for r in conditional:
        j = cad[r["job_id"]]
        (source,) = [
            s
            for s in rows
            if s["policy"] == r["policy"] and s["dcache_kib"] == r["dcache_kib"]
        ]
        for k in ["cycles", "elf_sha256", "hardware_sha256", "rtl_receipt_sha256"]:
            check(r[k] == source[k], "conditional source " + k)
        period = D(j["clock_ns"])
        elapsed = period * D(source["cycles"])
        c0 = weighted["2x4", 16][0]
        check(
            D(r["period_ns"]) == period
            and D(r["conditional_time_ns"]) == elapsed
            and r["mapped_area_at_period"] == j["area"]
            and D(r["slack_ns_at_period"]) == D(j["slack_ns"])
            and D(r["original_X5_tightest_tested_period_ns"]) == best
            and D(r["time_speedup_vs_original_X5_at_25ns"]) == c0 * D(25) / elapsed
            and D(r["time_speedup_vs_original_X5_at_tightest_tested_period"])
            == c0 * best / elapsed,
            "conditional cycle-period product",
        )
    return dict(
        table_sha256=digest(out / "performance_area.csv"),
        conditional_table_sha256=digest(out / "conditional_timing.csv"),
        checked_software_rows=checks,
        qualified_primary_rows=sum(x["qualified"] for x in checks),
        conditional_rows=len(conditional),
        qualified_frontier=frontier,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for path in ["stage8", "archive", "integration"]:
        p.add_argument(path, type=Path)
    p.add_argument("label")
    a = p.parse_args()
    revision = subprocess.check_output(
        ["git", "-C", a.stage8, "rev-parse", "HEAD"], text=True
    ).strip()
    result = dict(
        reviewer="/root/load_schedule",
        review="B to D independent CAD and performance-area review",
        source_revision=revision,
        status="PASS",
        subject=a.label,
        mapping=qualify(a.stage8, a.archive, a.label),
        performance=joins(a.stage8, a.integration),
    )
    print(json.dumps(result, indent=2))
