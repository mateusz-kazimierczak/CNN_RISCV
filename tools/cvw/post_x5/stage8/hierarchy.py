"""Reconcile mutually exclusive mapped-area partitions from independent final-DDC reports."""
import argparse
import csv
from decimal import Decimal
from pathlib import Path
import re

from tools import nthu_synth as dc
from .prepare import JOBS, RESULTS, ROOT, digest, read, require, save
from .reload import commands

ICACHE = "dut/ifu/bus.icache.icache"
DCACHE = "dut/lsu/bus.dcache.dcache"
PREDICTOR = "dut/ifu/bpred.bpred"
REGFILE = "dut/ieu/dp/regf"
BANK = "dut/ieu/dp/xdwmac8gen.bank"


def partition(path, hardware):
    text = path.read_text()
    area = Decimal(re.search(r"^Total cell area:\s*([\d.]+)", text, re.M)[1])
    # Long path names wrap to their own line. Global column includes descendants.
    rows = re.findall(r"^(dut(?:/\S+)?|wallypipelinedcorewrapper)\s+([\d.]+)\s+[\d.]+\s+[\d.]+"
                      r"\s+[\d.]+\s+[\d.]+\s+\S+[ \t]*$", text, re.M)
    h = {key: Decimal(value) for key, value in rows}
    require(len(h) == len(rows) and abs(h["wallypipelinedcorewrapper"] - area) <= Decimal(".00005"),
            "hierarchy report totals disagree")
    rf = h[REGFILE]
    bank = h[BANK] if hardware == "X4" else Decimal(0)
    require((BANK in h) == (hardware == "X4"), "unexpected accumulator hierarchy")
    parts = {"I-cache": h[ICACHE], "D-cache": h[DCACHE], "Branch predictor": h[PREDICTOR],
             "Integer register file": rf, "Depthwise bank module": bank,
             "Integer execute and control plus MDU": h["dut/ieu"] + h["dut/mdu.mdu"] - rf - bank}
    parts["Remaining logic"] = area - sum(parts.values())
    require(all(value >= 0 for value in parts.values()) and sum(parts.values()) == area, "invalid partition")
    arrays = {}
    for prefix in (ICACHE, DCACHE):
        for way in range(4):
            tag = f"{prefix}/CacheWays[{way}]/CacheTagMem"
            arrays[tag] = h[tag]
            for word in range(4):
                data = f"{prefix}/CacheWays[{way}]/word[{word}].wordram.CacheDataMem"
                arrays[data] = h[data]
    require(set(arrays) == {p for p in h if p.endswith(("CacheTagMem", "CacheDataMem"))},
            "unclassified cache array")
    return area, parts, arrays


def historical(archive):
    results, breakdown = {}, []
    for hardware, job in JOBS.items():
        name = "x4" if hardware == "X4" else "baseline"
        accepted = read(ROOT / "results/synthesis" / name / "summary.json")
        source = archive / "synth/results" / job
        hierarchy = "diagnostics/review/area_hierarchy.rpt"
        for filename, expected in accepted["evidence_sha256"].items():
            require(digest((source / filename).read_bytes()) == expected, "invalid retained evidence " + filename)
        metrics = dc.parse_reports(source)
        require((source / "status/state").read_text().strip() == "SUCCEEDED" and
                (source / "status/exit_code").read_text().strip() == "0" and metrics["constraint_violations"] == 0
                and metrics["drc_checked"] == 1 and metrics["blackbox_count"] == 0 and
                commands(source / "outputs/mapped.sdc") == commands(source / "diagnostics/review/reloaded.sdc"),
                "accepted job failed independent recheck")
        area, parts, arrays = partition(source / hierarchy, hardware)
        require(area == Decimal(str(accepted["area"])) == Decimal(str(metrics["area"])), "whole-core area differs")
        results[hardware] = {"area": str(area), "job_id": job, "source_sha256": digest((source/hierarchy).read_bytes()),
                             "array_subtrees": {p:str(v) for p,v in arrays.items()},
                             "array_excluded_area": str(area - sum(arrays.values())),
                             "cache_fraction": str((parts["I-cache"] + parts["D-cache"]) / area),
                             "slack_ns": metrics["slack_ns"]}
        for part, value in parts.items():
            breakdown.append([job, hardware, 16, 25, part, str(value), str(value / area)])
    with (RESULTS / "area_breakdown.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["job_id", "hardware", "dcache_kib", "clock_ns", "partition", "area", "area_fraction"])
        writer.writerows(breakdown)
    save(RESULTS / "historical_area.json", results)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", required=True, type=Path)
    historical(cli.parse_args().archive.resolve())
