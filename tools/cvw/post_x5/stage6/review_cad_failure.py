"""Review a terminal Stage 8 DRC failure against the raw DC reports and published joins."""

import argparse
from collections import Counter
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess

from review_cad_row import POST, joins, table
from review_synthesis import check, digest, read


def violations(path):
    # Restrict the match to net-level slack. The report also lists individual pins
    # on a violating transition net and would otherwise count the same rule twice.
    pattern = re.compile(
        r"^    Net: (\S+)\s+(max_transition|max_capacitance)\s+([\d.]+)\s+"
        r"- (?:Transition Time|Capacitance)\s+([\d.]+)\s+-+\s+"
        r"Slack\s+(-?[\d.]+)\s+\(VIOLATED\)",
        re.M,
    )
    content = path.read_text()
    entries = pattern.findall(content)
    check(
        len(entries) == len(re.findall(r"^    Net: ", content, re.M)),
        "unparsed net-level rule",
    )
    check(
        len({x[0] for x in entries}) == len(entries),
        "nets with multiple violated rules",
    )
    for _, _, limit, actual, slack in entries:
        check(
            Decimal(slack) < 0
            and abs(Decimal(limit) - Decimal(actual) - Decimal(slack))
            <= Decimal("0.000001"),
            "reported slack arithmetic",
        )
    return entries


def raw_review(stage, job_id, label):
    root = stage / "synth/results" / job_id
    results = stage / POST / "stage-8"
    summary, manifest = read(root / "summary.json"), read(root / "manifest.json")
    check(
        summary["job_id"] == manifest["job_id"] == job_id
        and summary["failure_reason"] == "constraints"
        and summary["state"] == (root / "status/state").read_text().strip() == "FAILED"
        and (root / "status/exit_code").read_text().strip() == "2",
        "terminal map failure",
    )
    report = root / "reports"
    checkpoints = {
        x[0]: x[1:]
        for x in (
            s.split("\t") for s in (report / "checkpoints.tsv").read_text().splitlines()
        )
    }
    check(
        set(checkpoints) == {"00-constrained", "10-mapped", "15-drc"}
        and all(
            not (root / f).exists()
            for f in [
                "outputs/mapped.v",
                "outputs/mapped.sdc",
                "outputs/flow_complete",
                "reports/metrics.tsv",
                "diagnostics/stage8-reload-a01",
            ]
        ),
        "failed mapping unexpectedly published a final product",
    )
    (fatal,) = (
        s
        for s in (root / "logs/dc.log").read_text().splitlines()
        if s.startswith("SYNTH_FATAL:")
    )
    check("constraint violations remain" in fatal, "fatal flow message")
    geo = label.rsplit("-", 1)[0]
    proof = read(results / "inputs" / (geo + ".json"))
    prefix = "inputs/build/experiments/post-x5/stage-8/inputs/" + geo + "/"
    files = {
        k[len(prefix) :]: v["sha256"]
        for k, v in manifest["files"].items()
        if k.startswith(prefix)
    }
    check(
        files == proof["source_sha256"]
        and sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()
        == proof["hardware_sha256"]
        and manifest["config"]["configuration_sha256"] == proof["configuration_sha256"]
        and manifest["setup"] == proof["setup"],
        "hardware/constraints witness",
    )
    metadata = (report / "library.rpt").read_text()
    check(
        re.search(r"Time Unit\s+: 1ns", metadata)
        and re.search(r"Capacitive Load Unit\s+: 1.000000ff", metadata),
        "library rule units",
    )
    entries = violations(report / "constraints.rpt")
    before = violations(report / "constraints_before_cleanup.rpt")
    counts = Counter(r[1] for r in entries)
    all_counts = Counter(
        re.findall(
            r"^    (max_transition|max_capacitance)\s+[\d.]+",
            (report / "constraints_all.rpt").read_text(),
            re.M,
        )
    )
    check(counts == all_counts, "final raw constraint report agreement")
    qor = (report / "qor.rpt").read_text()
    for field, expected in [
        ("Nets With Violations", len(entries)),
        ("Max Trans Violations", counts["max_transition"]),
        ("Max Cap Violations", counts["max_capacitance"]),
    ]:
        check(int(re.search(field + r":\s+(\d+)", qor)[1]) == expected, field)
    worst = {}
    for kind in counts:
        candidates = [r for r in entries if r[1] == kind]
        net, _, limit, actual, slack = min(candidates, key=lambda r: Decimal(r[4]))
        worst[kind] = dict(
            example_net=net,
            limit=limit,
            observed=actual,
            slack=slack,
            equally_worst=sum(Decimal(r[4]) == Decimal(slack) for r in candidates),
            unit="ns" if kind == "max_transition" else "fF",
        )
    timing = (report / "timing.rpt").read_text()
    setup = min(
        Decimal(x)
        for x in re.findall(r"^  slack \((?:MET|VIOLATED)\)\s+(\S+)", timing, re.M)
    )
    area = re.search(
        r"^Total cell area:\s*([\d.]+)", (report / "area.rpt").read_text(), re.M
    )[1]
    check(
        Decimal(re.search(r"Critical Path Slack:\s+([-\d.]+)", qor)[1]) == setup
        and Decimal(re.search(r"^  Cell Area:\s+([\d.]+)", qor, re.M)[1])
        == Decimal(area),
        "exploratory QoR cross-check",
    )
    setup_paths_violated = int(
        re.search(r"Design  WNS:.*?Number of Violating Paths: (\d+)", qor)[1]
    )
    used = [
        "manifest.json",
        "summary.json",
        "status/state",
        "status/exit_code",
        "logs/dc.log",
        *(
            "reports/" + f
            for f in [
                "constraints.rpt",
                "constraints_all.rpt",
                "constraints_before_cleanup.rpt",
                "checkpoints.tsv",
                "qor.rpt",
                "area.rpt",
                "timing.rpt",
                "library.rpt",
            ]
        ),
    ]
    return dict(
        dc_terminal_state="FAILED",
        worker_exit_code=2,
        fatal_message=fatal,
        input_files_verified=len(files),
        before_cleanup=dict(Counter(r[1] for r in before)),
        after_cleanup=dict(counts),
        violating_nets=len(entries),
        worst_by_rule=worst,
        exploratory_cell_area=area,
        exploratory_setup_slack_ns=str(setup),
        setup_paths_violated=setup_paths_violated,
        critical_startpoint=re.search(r"  Startpoint: (\S+)", timing)[1],
        critical_endpoint=re.search(r"  Endpoint: (\S+)", timing)[1],
        checkpoints=checkpoints,
        final_checkpoint_emitted=False,
        raw_sha256={f: digest(root / f) for f in used},
    )


def exclusion(stage, integration, label, job_id, raw):
    results = stage / POST / "stage-8"
    (row,) = [
        r for r in table(results / "cache_synthesis.csv") if r["job_id"] == job_id
    ]
    check(
        row["status"] == "FAIL"
        and not any(
            row[k]
            for k in ["area", "slack_ns", "final_ddc_sha256", "reloaded_slack_ns"]
        )
        and Decimal(row["exploratory_area"]) == Decimal(raw["exploratory_cell_area"])
        and Decimal(row["exploratory_slack_ns"])
        == Decimal(raw["exploratory_setup_slack_ns"]),
        "published failure disposition",
    )
    compared = joins(stage, integration)
    excluded = [r for r in compared["checked_software_rows"] if r["job"] == job_id]
    check(
        excluded and all(not r["qualified"] for r in excluded),
        "failed hardware assigned qualified cost",
    )
    for name in ["area_breakdown.csv", "array_exclusion.csv", "conditional_timing.csv"]:
        check(
            job_id not in {r["job_id"] for r in table(results / name)},
            name + " contains failed job",
        )
    supplied = results / "receipts" / (label + "-failure.json")
    seal = read(supplied)
    check(
        seal["job_id"] == job_id
        and seal["subject"] == label
        and seal["status"] == "FAIL"
        and seal["qualified_area"] is None
        and not seal["final_ddc_available"]
        and seal["setup_paths_violated"] == raw["setup_paths_violated"]
        and seal["reason"] == "constraints"
        and seal["violating_nets"] == raw["violating_nets"]
        and seal["violations_before_cleanup"] == raw["before_cleanup"]
        and seal["violations_after_cleanup"] == raw["after_cleanup"]
        and seal["diagnostic_cell_area"] == raw["exploratory_cell_area"]
        and seal["diagnostic_setup_slack_ns"] == raw["exploratory_setup_slack_ns"],
        "peer failure receipt",
    )
    for name, expected in seal["files_sha256"].items():
        check(digest(stage / "synth/results" / job_id / name) == expected, name)
    for point, (path, size, h) in raw["checkpoints"].items():
        check(
            seal["checkpoints"][point] == dict(path=path, bytes=int(size), sha256=h),
            "peer checkpoint",
        )
    sweep = [
        r for r in table(results / "timing_sweep.csv") if Decimal(r["clock_ns"]) < 25
    ]
    check(
        len(sweep) == 6
        and all(
            r["status"] == "SKIPPED" and not r["job_id"] and not r["area"]
            for r in sweep
        ),
        "unrun optional clocks",
    )
    recovered = [
        r for r in compared["checked_software_rows"] if r["policy"] == "scheduled mixed"
    ]
    check(
        {r["dcache_kib"] for r in recovered} == {16, 64}
        and len({r["retired"] for r in recovered}) == 1,
        "scheduled same-ELF bridge retirement",
    )
    aliases = {
        r["elf_sha256"]
        for r in table(results / "performance_area.csv")
        if r["policy"] == "scheduled mixed"
    }
    check(len(aliases) == 1, "scheduled bridge ELF")
    return dict(
        qualified_normalizations_and_pareto_excluded=True,
        skipped_optional_clocks=len(sweep),
        peer_failure_receipt_sha256=digest(supplied),
        excluded_software_rows=[
            dict(policy=r["policy"], cycles=r["cycles"]) for r in excluded
        ],
        full_join_review=compared,
        primary_matrix_sha256=digest(results / "cache_synthesis.csv"),
    )


def access_review(stage):
    label = "X4-d32k-w4-l64-25ns"
    out = stage / POST / "stage-8"
    attempt = stage / "build/experiments/post-x5/stage-8/a01"
    sealed = out / "receipts/32k-access-a01.json"
    access = read(sealed)
    before, after, error = [
        attempt / p
        for p in ["doctor.log", "32k-access-recheck.log", "queue-error.json"]
    ]
    before_lines = set(before.read_text().splitlines())
    after_lines = set(after.read_text().splitlines())
    check(
        digest(before) == access["initial_doctor_log_sha256"]
        and digest(after) == access["recheck_log_sha256"]
        and access["attempt_error"] == read(error)
        and read(error)["message"] == "fresh CAD access preflight failed",
        "preflight identity",
    )
    check(
        set(access["before"]) <= before_lines
        and {"PASS_GROUP_ee6455", "PASS_LIBRARY_READABLE"} <= before_lines
        and set(access["after"]) <= after_lines
        and {
            "FAIL_GROUP_ee6455",
            "FAIL_LIBRARY_READABLE",
            "PASS_WORK_DIRECTORY",
            "GROUPS=course",
        }
        <= after_lines,
        "observed access change",
    )
    check(
        access["host"] == "ws24"
        and access["subject"] == label
        and access["status"] == "BLOCKED"
        and access["job_id"] is None
        and access["submit_intent_exists"] is False
        and not (attempt / (label + ".submit.log")).exists(),
        "32 KiB submit intent",
    )
    for folder in (stage / "synth/results").iterdir():
        if (folder / "manifest.json").is_file():
            submitted = read(folder / "manifest.json")
            check(
                submitted["config"]["name"] != label
                and not any("inputs/X4-d32k-w4-l64/" in k for k in submitted["files"]),
                "local 32 KiB submission",
            )
    (row,) = [r for r in table(out / "cache_synthesis.csv") if r["dcache_kib"] == "32"]
    check(
        row["status"] == "BLOCKED"
        and not any(
            row[k]
            for k in [
                "job_id",
                "area",
                "slack_ns",
                "exploratory_area",
                "exploratory_slack_ns",
                "final_ddc_sha256",
            ]
        ),
        "blocked CAD row",
    )
    candidates = [
        r for r in table(out / "performance_area.csv") if r["dcache_kib"] == "32"
    ]
    check(
        {r["policy"] for r in candidates} == {"2x4", "4x2", "mixed"}
        and all(
            r["area_status"] == "BLOCKED"
            and not any(
                r[k]
                for k in [
                    "synthesis_job",
                    "area",
                    "throughput_per_area_vs_X5",
                    "area_ratio_vs_X5",
                    "throughput_per_area_vs_B1",
                    "area_ratio_vs_B1",
                    "pareto_among_qualified",
                ]
            )
            for r in candidates
        ),
        "blocked performance rows",
    )
    check(
        all(
            not any(r["dcache_kib"] == "32" for r in table(out / name))
            for name in [
                "array_exclusion.csv",
                "area_breakdown.csv",
                "conditional_timing.csv",
            ]
        ),
        "32 KiB cost/latency leakage",
    )
    return dict(
        reviewer="/root/load_schedule",
        subject=label,
        status="BLOCKED before submission",
        job_id=None,
        verified_at_utc=access["access_recheck_utc"],
        course_group_observed=False,
        library_readable=False,
        work_directory_available=True,
        dc_version="X-2025.06",
        submit_intent_exists=False,
        local_job_manifest_exists=False,
        qualified_cost_rows=0,
        software_cycle_rows=len(candidates),
        peer_receipt_sha256=digest(sealed),
        raw_sha256={p.name: digest(p) for p in [before, after, error]},
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage8", type=Path)
    parser.add_argument("integration", type=Path)
    parser.add_argument("label")
    parser.add_argument("job_id")
    a = parser.parse_args()
    verification = raw_review(a.stage8, a.job_id, a.label)
    revision = subprocess.check_output(
        ["git", "-C", a.stage8, "rev-parse", "HEAD"], text=True
    ).strip()
    result = dict(
        reviewer="/root/load_schedule",
        status="PASS for independent review of failed CAD row",
        review="B to D independent strict-closure and cost-exclusion review",
        source_revision=revision,
        subject=a.label,
        job_id=a.job_id,
        mapping=verification,
        publication=exclusion(a.stage8, a.integration, a.label, a.job_id, verification),
    )
    result["blocked_primary"] = access_review(a.stage8)
    print(json.dumps(result, indent=2))
