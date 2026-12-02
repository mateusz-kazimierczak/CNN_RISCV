"""Independent read-only review of Stage 8 frozen sources, smoke and historical area."""

import argparse
import csv
from collections import defaultdict
from decimal import Decimal as D
from hashlib import sha256
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parents[4]


def read(p):
    return json.loads(p.read_text())


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def check(expr, label):
    if not expr:
        raise ValueError(str(label))


def raw_hierarchy(path):
    """Assign local (exclusive) row areas once instead of subtracting parent global areas."""
    pending = None
    data = {}
    for line in (
        path.read_text().split("Hierarchical area distribution")[1].splitlines()
    ):
        s = line.split()
        if not s:
            continue
        if (
            s[0] == "wallypipelinedcorewrapper"
            or s[0] == "dut"
            or s[0].startswith("dut/")
        ):
            pending = s.pop(0)
        if pending and len(s) == 6 and s[0][0].isdigit():
            check(pending not in data, "duplicate hierarchy row")
            data[pending] = (D(s[0]), sum(map(D, s[2:5])))
            pending = None
    return data


def hierarchy(stage, archive):
    out = stage / "results/experiments/post-x5/stage-8"
    report = read(out / "historical_area.json")
    with (out / "area_breakdown.csv").open() as f:
        parts = list(csv.DictReader(f))
    prefixes = [
        ("dut/ifu/bus.icache.icache", "I-cache"),
        ("dut/lsu/bus.dcache.dcache", "D-cache"),
        ("dut/ifu/bpred.bpred", "Branch predictor"),
        ("dut/ieu/dp/regf", "Integer register file"),
        ("dut/ieu/dp/xdwmac8gen.bank", "Depthwise bank module"),
        ("dut/ieu", "Integer execute and control plus MDU"),
        ("dut/mdu.mdu", "Integer execute and control plus MDU"),
    ]
    results = {}
    for hw, row in report.items():
        job = archive / "synth/results" / row["job_id"]
        archive_gate = read(
            stage
            / "results/synthesis"
            / ("baseline" if hw == "B0" else "x4")
            / "summary.json"
        )
        for name, h in archive_gate["evidence_sha256"].items():
            check(digest(job / name) == h, name)
        review = job / "diagnostics/review"
        check(
            "REVIEW_COMPLETE" in (review / "dc.log").read_text().splitlines(),
            "DDC reread marker",
        )
        checkpoint = read(job / "summary.json")["checkpoints"]["20-final"]
        check(
            (review / "checkpoint-before.sha256").read_text().split()[0]
            == checkpoint["sha256"],
            "checkpoint binding",
        )
        check(
            "20-final.ddc: OK" in (review / "checkpoint-after.log").read_text(),
            "DDC integrity",
        )
        sec = lambda p: [
            l.strip()
            for l in p.read_text().splitlines()
            if l.strip() and not l.lstrip().startswith("#")
        ]
        check(
            sec(review / "reloaded.sdc") == sec(job / "outputs/mapped.sdc"),
            "mapped/reloaded SDC",
        )
        report_path = review / "area_hierarchy.rpt"
        lines = report_path.read_text()
        check(
            "Version: X-2025.06" in lines and "saed32rvt_tt1p05v25c" in lines,
            "flow/PVT",
        )
        total = D(re.search(r"^Total cell area:\s*([\d.]+)", lines, re.M)[1])
        m = raw_hierarchy(report_path)
        check(
            total == D(row["area"]) and digest(report_path) == row["source_sha256"],
            "historical area report",
        )
        check(
            (job / "status/state").read_text().strip() == "SUCCEEDED"
            and "(VIOLATED)" not in (review / "constraints.rpt").read_text(),
            "closure",
        )
        local = defaultdict(lambda: D(0))
        for path, (_, value) in m.items():
            cat = next(
                (
                    name
                    for key, name in prefixes
                    if path == key or path.startswith(key + "/")
                ),
                "Remaining logic",
            )
            local[cat] += value
        published = {
            r["partition"]: D(r["area"])
            for r in parts
            if r["hardware"] == hw and r["job_id"] == row["job_id"]
        }
        check(sum(published.values()) == total, "partition reconciliation")
        diffs = {cat: abs(local[cat] - expected) for cat, expected in published.items()}
        check(
            max(diffs.values()) < D("0.003"),
            "membership/area mismatch beyond raw four-decimal rounding",
        )
        arrays = {
            name: value[0]
            for name, value in m.items()
            if name.endswith(("/CacheTagMem", ".CacheDataMem"))
        }
        check(
            len(arrays) == 40 and set(arrays) == set(row["array_subtrees"]),
            "array subtree membership",
        )
        check(
            all(not x.startswith(y + "/") for x in arrays for y in arrays if x != y),
            "nested array subtree",
        )
        check(
            total - sum(arrays.values()) == D(row["array_excluded_area"]),
            "array-excluded total",
        )
        results[hw] = dict(
            job=row["job_id"],
            area=str(total),
            hierarchy_rows=len(m),
            exclusive_partition_max_abs_difference=str(max(diffs.values())),
            array_subtrees=len(arrays),
            array_excluded_area=str(total - sum(arrays.values())),
            verified_archived_files=len(archive_gate["evidence_sha256"]),
            final_ddc_sha256=checkpoint["sha256"],
            hierarchy_sha256=digest(report_path),
        )
    return results


def source_cohort(stage, archive):
    root = stage / "results/experiments/post-x5/stage-8"
    results = {}
    for p in sorted((root / "inputs").glob("*.json")):
        proof = read(p)
        geom = proof["dcache_kib"]
        hw = proof["hardware"]
        base = archive / "synth/results" / proof["accepted_base_job"] / "manifest.json"
        old = read(base)
        check(digest(base) == proof["base_manifest_sha256"], "base manifest hash")
        saved = stage / "build/experiments/post-x5/stage-8/inputs" / p.stem
        cfg = read(
            stage
            / "build/experiments/post-x5/stage-8/configs"
            / (p.stem + "-25ns.json")
        )
        expected = {
            Path(f).relative_to(f"build/cvw/cad/{hw}").as_posix()
            for role in ["sources", "headers", "constraints"]
            for f in old["config"][role]
        }
        check(set(proof["source_sha256"]) == expected, "source file membership")
        for path, actual in proof["source_sha256"].items():
            file = saved / path
            check(actual == digest(file), "on-disk payload hash")
            source_name = f"build/cvw/cad/{hw}/{path}"
            historical = archive / source_name
            check(
                digest(historical) == old["files"]["inputs/" + source_name]["sha256"],
                "old payload binding",
            )
            if path == "synthDC/config.vh":
                first = historical.read_text()
                target = first.replace(
                    "DCACHE_WAYSIZEINBYTES = 32'd4096;",
                    f"DCACHE_WAYSIZEINBYTES = 32'd{geom*256};",
                )
                check(
                    target == file.read_text()
                    and "USE_SRAM = 0;" in target
                    and "DCACHE_NUMWAYS = 32'd4;" in target
                    and "DCACHE_LINELENINBITS = 32'd512;" in target,
                    "cache-only config equivalence",
                )
            else:
                check(
                    file.read_bytes() == historical.read_bytes(),
                    "noncache geometry drift",
                )
        new = {k: v for k, v in proof["setup"].items() if k != "scope"}
        check(
            new == {k: v for k, v in old["setup"].items() if k != "scope"}, "CAD setup"
        )
        check(
            new["clock"] == {"period_ns": 25, "port": "clk", "uncertainty_ns": 0.1}
            and new["input_delay_ns"] == new["output_delay_ns"] == 1
            and new["top"] == "wallypipelinedcorewrapper"
            and new["reset_false_path"]
            and new["corner"] == "tt1p05v25c",
            "historical constraints",
        )
        check(
            not any(
                "testbench" in f
                or "/uncore/" in f
                or f.endswith("wallypipelinedsoc.sv")
                for f in cfg["sources"]
            ),
            "source boundary",
        )
        g = proof["geometry"]["elaborated"]
        check(
            (
                g["d_sets"],
                g["d_ways"],
                g["d_line_bytes"],
                g["i_sets"],
                g["i_ways"],
                g["i_line_bytes"],
            )
            == (geom * 4, 4, 64, 64, 4, 64),
            "sets/ways/lines",
        )
        sim = stage / proof["simulation_receipt"]
        check(
            digest(sim) == proof["simulation_receipt_sha256"],
            "simulation source receipt",
        )
        if hw == "X4":
            sr = read(sim)
            check(
                sr["status"] == "PASS"
                and sr["integration"]["config_sha256"] == proof["configuration_sha256"],
                "sim/config join",
            )
        results[p.stem] = dict(
            files=len(expected),
            hardware_sha256=proof["hardware_sha256"],
            geometry_sets=g["d_sets"],
            proof_sha256=digest(p),
            unique_change="none" if geom == 16 else "DCACHE_WAYSIZEINBYTES",
        )
    return results


def smoke(stage):
    record = read(
        stage / "results/experiments/post-x5/stage-8/receipts/preflight-a01.json"
    )
    for f, h in record["local_preflight_log_sha256"].items():
        check(digest(stage / "build/experiments/post-x5/stage-8/a01" / f) == h, f)
    job = stage / "synth/results" / record["smoke_job"]
    for f, h in record["smoke_raw_sha256"].items():
        check(digest(job / f) == h, f)
    raw = dict(
        line.split("\t")
        for line in (job / "reports/metrics.tsv").read_text().splitlines()
    )
    check(
        raw["cell_count"] == "102"
        and raw["blackbox_count"] == "0"
        and raw["constraint_violations"] == "0"
        and raw["drc_checked"] == "1"
        and D(raw["slack_ns"]) > 0
        and D(raw["area"]) == D("440.431557"),
        "smoke strict mapping",
    )
    dc = (stage / "build/experiments/post-x5/stage-8/a01/doctor.log").read_text()
    check("PASS_GROUP_ee6455" in dc and "PASS_WORK_DIRECTORY" in dc, "access doctor")
    check(
        (job / "status/state").read_text().strip() == "SUCCEEDED"
        and (job / "status/exit_code").read_text().strip() == "0",
        "smoke terminal state",
    )
    return {
        "job": record["smoke_job"],
        "area": raw["area"],
        "setup_slack_ns": raw["slack_ns"],
        "state": "SUCCEEDED",
        "raw_artifact_hashes_verified": len(record["smoke_raw_sha256"]),
        "preflight_log_hashes_verified": len(record["local_preflight_log_sha256"]),
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage8", type=Path)
    p.add_argument("archive", type=Path)
    a = p.parse_args()
    payload = dict(
        reviewer="/root/load_schedule",
        scope="frozen Stage 8 preparation, fresh CAD access/smoke, historical area and raw DDC rereviews",
        status="PASS for reviewed controls only",
        preparation=source_cohort(a.stage8, a.archive),
        historical=hierarchy(a.stage8, a.archive),
        preflight=smoke(a.stage8),
        new_geometry_area="PENDING independent final checkpoint verification",
        implementation_finding="At initial review reload.py indexed the final checkpoint by path; fresh and historical manifests key by stage 20-final. Reported before 8 KiB reload, fixed in 764455e; independently compared the corrected accessor against the raw 20-final TSV row in all three archives.",
    )
    print(json.dumps(payload, indent=2))
