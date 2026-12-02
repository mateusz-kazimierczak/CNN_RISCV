"""Collect matched pre-layout area and cycle evidence at the shared clock."""

import argparse
import csv
from collections import Counter
from decimal import Decimal
from pathlib import Path
import re

from tools import nthu_synth as dc
from .bridge import verify as verify_scheduled_bridge
from .hierarchy import partition
from .prepare import BUILD, JOBS, RESULTS, ROOT, digest, read, require, save
from .queue import PRIMARY, SWEEP
from .reload import REVIEW, commands, final_checkpoint

POST = ROOT / "results/experiments/post-x5"
GOLDEN = "6df1afb3691f347c05e8e671989c0c2121a6a295ec52a38b11c1422db03e070e"


def write_table(path, rows):
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def library_signature(report):
    # DC labels the report-generation timestamp separately from the vendor's
    # technology creation date. Preserve every other byte of reported metadata.
    raw = report.read_bytes()
    cleaned, n = re.subn(rb"(?m)^Date[ \t]*:[^\n]*$", b"Date: (run timestamp)", raw)
    require(
        n == 1
        and b"Library: saed32rvt_tt1p05v25c" in raw
        and re.search(rb"Temperature\s*:\s*25\.00\b", raw)
        and re.search(rb"nom_voltage\s*:\s*1\.05\b", raw),
        "wrong mapped technology report",
    )
    return digest(cleaned)


def failed_constraints(raw, identity, label, row, gold_lib):
    job = raw.name
    summary = read(raw / "summary.json")
    manifest = read(raw / "manifest.json")
    require(summary["job_id"] == job and summary["failure_reason"] == "constraints", "failed job identity")
    require(manifest["config"]["configuration_sha256"] == identity["configuration_sha256"]
            and manifest["setup"] == identity["setup"] | {
                "clock": identity["setup"]["clock"] | {"period_ns": float(row["clock_ns"])}
            }, "failed job configuration mismatch")
    require(library_signature(raw / "reports/library.rpt") == gold_lib, "failed job library mismatch")
    paths = ["summary.json", "manifest.json", "reports/library.rpt", "reports/checkpoints.tsv",
             "reports/constraints_before_cleanup.rpt", "reports/constraints.rpt", "reports/qor.rpt",
             "reports/area.rpt", "reports/timing.rpt", "logs/dc.log", "status/ended_at", "status/exit_code"]
    hashes = {name: digest((raw / name).read_bytes()) for name in paths}
    def count_rules(name):
        report = (raw / "reports" / name).read_text()
        return dict(Counter(re.findall(r"^    (max_capacitance|max_transition)\s+[\d.]+", report, re.M)))
    before = count_rules("constraints_before_cleanup.rpt")
    after = count_rules("constraints.rpt")
    qor = (raw / "reports/qor.rpt").read_text()
    nets = int(re.search(r"Nets With Violations:\s*(\d+)", qor)[1])
    for name, key in (("Max Cap", "max_capacitance"), ("Max Trans", "max_transition")):
        require(int(re.search(name + r" Violations:\s*(\d+)", qor)[1]) == after.get(key, 0),
                "QoR and final electrical constraints disagree")
    checkpoints = {t[0]: {"path": t[1], "bytes": int(t[2]), "sha256": t[3]}
                   for t in csv.reader((raw / "reports/checkpoints.tsv").read_text().splitlines(), delimiter="\t")}
    log = (raw / "logs/dc.log").read_text()
    require(nets > 0 and "SYNTH_FATAL: constraint violations remain" in log
            and "20-final" not in checkpoints and "15-drc" in checkpoints,
            "unverified post-cleanup electrical failure")
    return dict(status="FAIL", subject=label, job_id=job, reason=summary["failure_reason"],
                hardware_sha256=identity["hardware_sha256"], normalized_library_report_sha256=gold_lib,
                ended_at=(raw / "status/ended_at").read_text().strip(),
                violations_before_cleanup=before, violations_after_cleanup=after,
                violating_nets=nets, setup_paths_violated=int(float(re.search(r"No. of Violating Paths:\s*([\d.]+)", qor)[1])),
                diagnostic_cell_area=row["exploratory_area"], diagnostic_setup_slack_ns=row["exploratory_slack_ns"],
                reported_cpu_seconds=int(re.search(r"CPU usage for this session (\d+) seconds", log)[1]),
                checkpoints=checkpoints, final_ddc_available=False, qualified_area=None, files_sha256=hashes)


def synthesis(archive, attempt):
    state = read(attempt / "queue.json")
    gold_lib = library_signature(
        archive / "synth/results" / JOBS["X4"] / "reports/library.rpt"
    )
    rows, parts, arrays, run_index = [], [], [], []
    primary = ["B0-d16k-w4-l64-25ns", "X4-d16k-w4-l64-25ns", *PRIMARY]
    for label in primary + SWEEP:
        hw, kib, ns = re.fullmatch(r"(B0|X4)-d(\d+)k-w4-l64-([\d.]+)ns", label).groups()
        geo_name = label.rsplit("-", 1)[0]
        identity = read(RESULTS / "inputs" / (geo_name + ".json"))
        historical = label in primary[:2]
        q = state["rows"].get(label, {})
        job = JOBS[hw] if historical else q.get("job_id")
        status = "PASS" if historical else q.get("status", "QUEUED")
        reason = q.get("reason")
        access = RESULTS / "receipts/32k-access-a01.json"
        if label == "X4-d32k-w4-l64-25ns" and status == "QUEUED" and access.exists() and not (
            attempt / (label + ".submit.log")
        ).exists():
            receipt = read(access)
            require(receipt["subject"] == label and receipt["status"] == "BLOCKED"
                    and "FAIL_LIBRARY_READABLE" in receipt["after"], "unverified access block")
            status, reason = "BLOCKED", "ee6455 group and SAED32 RVT library unavailable at preflight"
        if label in SWEEP and status == "QUEUED" and any(
            state["rows"].get(n, {}).get("status") == "FAIL" for n in PRIMARY
        ):
            status, reason = "SKIPPED", "primary 25 ns cohort did not qualify"
        row = {
            "hardware": hw,
            "dcache_kib": int(kib),
            "ways": 4,
            "line_bytes": 64,
            "clock_ns": ns,
            "job_id": job,
            "status": status,
            "evidence": "historical independent reload" if historical else "new run",
            "hardware_sha256": identity["hardware_sha256"],
            "config_sha256": identity["configuration_sha256"],
            "area": None,
            "slack_ns": None,
            "reloaded_slack_ns": None,
            "exploratory_area": None,
            "exploratory_slack_ns": None,
            "arrival_ns": None,
            "required_ns": None,
            "startpoint": None,
            "endpoint": None,
            "cell_count": None,
            "electrical_timing_violations": None,
            "final_ddc_sha256": None,
            "sdc_commands": None,
            "reason": reason,
        }
        ri = {
            "label": label,
            "job_id": job,
            "status": status,
            "historical": historical,
            "setup_sha256": digest(
                (RESULTS / "inputs" / (geo_name + ".json")).read_bytes()
            ),
        }
        if status == "PASS":
            raw = (archive / "synth/results" if historical else dc.RESULTS) / job
            folder = raw / ("diagnostics/review" if historical else REVIEW)
            cfg = read(raw / "manifest.json")
            require(
                cfg["config"]["configuration_sha256"]
                == identity["configuration_sha256"]
                and cfg["setup"]
                == identity["setup"]
                | {"clock": identity["setup"]["clock"] | {"period_ns": float(ns)}},
                "accepted setup mismatch",
            )
            fetched = read(raw / "summary.json")
            metrics = dc.parse_reports(raw)
            require(
                library_signature(raw / "reports/library.rpt") == gold_lib,
                "observed library metadata differs from default",
            )
            ri["normalized_library_report_sha256"] = gold_lib
            require(
                fetched["state"] == "SUCCEEDED"
                and metrics["drc_checked"] == 1
                and metrics["constraint_violations"] == 0
                and metrics["blackbox_count"] == 0
                and metrics["slack_ns"] >= 0,
                "unclean result",
            )
            if historical:
                public = read(
                    ROOT
                    / "results/synthesis"
                    / ("baseline" if hw == "B0" else "x4")
                    / "summary.json"
                )
                for name, h in public["evidence_sha256"].items():
                    require(
                        digest((raw / name).read_bytes()) == h,
                        "retained source changed " + name,
                    )
            else:
                seal = read(RESULTS / "receipts" / (label + ".json"))
                require(
                    seal["status"] == "PASS"
                    and seal["job_id"] == job
                    and seal["final_ddc_sha256"] == final_checkpoint(fetched)
                    and digest((raw / "manifest.json").read_bytes())
                    == seal["input_manifest_sha256"],
                    "unverified final DDC",
                )
                for name, h in seal["files_sha256"].items():
                    require(
                        digest((raw / name).read_bytes()) == h,
                        "changed reload evidence " + name,
                    )
            serialized = commands(raw / "outputs/mapped.sdc")
            require(
                serialized == commands(folder / "reloaded.sdc"), "final SDC mismatch"
            )
            control = commands(
                archive / "synth/results" / JOBS["X4"] / "outputs/mapped.sdc"
            )
            if ns == "25":
                require(control == serialized, "changed serialized 25 ns commands")
            else:
                # DC serializes create_clock using the target's full and half-period.
                # Every other constraint, including driver, load and I/O, must match exactly.
                separate = lambda ls: [
                    cmd for cmd in ls if not cmd.startswith("create_clock ")
                ]
                require(
                    len(control) == len(serialized) == 701
                    and separate(control) == separate(serialized)
                    and sum(cmd.startswith("create_clock ") for cmd in serialized) == 1,
                    "clock sweep changes unrelated SDC",
                )
                clock = next(
                    cmd for cmd in serialized if cmd.startswith("create_clock ")
                )
                require(
                    Decimal(re.search(r"-period\s+([\d.]+)", clock)[1]) == Decimal(ns),
                    "unexpected tested target",
                )
            timing = (folder / "timing_max.rpt").read_text()
            require(
                re.search(
                    r"Operating Conditions:\s*tt1p05v25c\s+Library:\s*saed32rvt_tt1p05v25c",
                    timing,
                ),
                "independent timing path uses a different operating condition",
            )
            value = lambda pattern: re.search(pattern, timing, re.M)[1]
            positive = value(r"slack\s*\(MET\)\s*([\d.eE+\-]+)")
            area, changes, ram = partition(folder / "area_hierarchy.rpt", hw)
            require(
                area == Decimal(str(metrics["area"]))
                and abs(float(positive) - metrics["slack_ns"]) < 0.0001,
                "raw-vs-DDC area/timing",
            )
            row.update(
                area=str(area),
                slack_ns=metrics["slack_ns"],
                reloaded_slack_ns=positive,
                startpoint=value(r"^  Startpoint: (\S+)"),
                endpoint=value(r"^  Endpoint: (\S+)"),
                arrival_ns=value(r"^\s*data arrival time\s+([\d.]+)\s*$"),
                required_ns=value(r"^\s*data required time\s+([\d.]+)\s*$"),
                cell_count=int(metrics["cell_count"]),
                electrical_timing_violations=0,
                final_ddc_sha256=final_checkpoint(fetched),
                sdc_commands=len(serialized),
            )
            ri["raw_sha256"] = {
                str(f.relative_to(raw)): digest(f.read_bytes())
                for f in [
                    raw / "manifest.json",
                    raw / "reports/metrics.tsv",
                    raw / "reports/checkpoints.tsv",
                    raw / "outputs/mapped.sdc",
                    raw / "outputs/mapped.v",
                    folder / "area_hierarchy.rpt",
                    folder / "timing_max.rpt",
                    folder / "reloaded.sdc",
                ]
            }
            compact = RESULTS / "reports" / job
            compact.mkdir(parents=True, exist_ok=True)
            for archive_file in [
                folder / "area_hierarchy.rpt",
                folder / "timing_max.rpt",
                folder / "constraints.rpt",
                raw / "reports/metrics.tsv",
                raw / "reports/checkpoints.tsv",
            ]:
                copy = compact / archive_file.name
                data = archive_file.read_bytes()
                if copy.exists():
                    require(copy.read_bytes() == data, "immutable raw report changed")
                else:
                    copy.write_bytes(data)
            if ns == "25":
                for k, v in changes.items():
                    parts.append(
                        {
                            "job_id": job,
                            "hardware": hw,
                            "dcache_kib": int(kib),
                            "clock_ns": ns,
                            "partition": k,
                            "area": str(v),
                            "area_fraction": str(v / area),
                        }
                    )
                arrays.append(
                    {
                        "job_id": job,
                        "hardware": hw,
                        "dcache_kib": int(kib),
                        "whole_area": str(area),
                        "data_and_tag_subtrees": len(ram),
                        "data_and_tag_area": str(sum(ram.values())),
                        "array_excluded_area": str(area - sum(ram.values())),
                    }
                )
        elif status == "FAIL":
            raw = dc.RESULTS / job
            require(
                read(raw / "summary.json")["state"] == "FAILED",
                "terminal failure snapshot absent",
            )
            # Some DRC/timing failures occur after the final reports were written.
            # Do not use these observations for closure, normalized area or Pareto comparisons.
            for name, regex, column in [
                ("area.rpt", r"Total cell area:\s*([\d.]+)", "exploratory_area"),
                (
                    "timing.rpt",
                    r"slack\s*\([A-Z]+\)\s*([+\-\d.eE]+)",
                    "exploratory_slack_ns",
                ),
            ]:
                report = raw / "reports" / name
                if report.is_file():
                    match = re.search(regex, report.read_text())
                    if match:
                        row[column] = match[1]
                        ri.setdefault("exploratory_report_sha256", {})[name] = digest(
                            report.read_bytes()
                        )
            if row["reason"] == "constraints":
                rec = failed_constraints(raw, identity, label, row, gold_lib)
                receipt_path = RESULTS / "receipts" / (label + "-failure.json")
                save(receipt_path, rec)
                ri["failure_receipt_sha256"] = digest(receipt_path.read_bytes())
                row["electrical_timing_violations"] = rec["violating_nets"]
        rows.append(row)
        run_index.append(ri)
    write_table(RESULTS / "cache_synthesis.csv", rows[: len(primary)])
    write_table(
        RESULTS / "timing_sweep.csv", [r for r in rows if r["dcache_kib"] in (16, 64)]
    )
    write_table(RESULTS / "area_breakdown.csv", parts)
    write_table(RESULTS / "array_exclusion.csv", arrays)
    save(
        RESULTS / "run_index.json",
        {"primary": primary, "optional": SWEEP, "jobs": run_index},
    )
    return rows[: len(primary)]


def performance(synth, integration=None):
    measured = []

    def add(label, hw, kib, name, base=POST):
        p = base / name
        run = read(p)
        events = read(p.with_name("events.json"))
        row = next(r for r in synth if r["hardware"] == hw and r["dcache_kib"] == kib)
        require(
            run["status"] == "PASS"
            and run["output_bytes_compared"] == 1000
            and run["output_sha256"]
            == digest(p.with_name("output.bin").read_bytes())
            == GOLDEN
            and run["events_sha256"] == digest(p.with_name("events.json").read_bytes())
            and run["integration"]["config_sha256"] == row["config_sha256"],
            "simulation or geometry changed",
        )
        identity = read(RESULTS / "inputs" / (f"{hw}-d{kib}k-w4-l64.json"))
        require(
            run["integration"]["wally_revision"] == identity["wally_revision"],
            "Wally revision mismatch",
        )
        for source, h in run["integration"]["files_sha256"].items():
            if source.startswith(("config/shared/", "src/")):
                require(
                    identity["source_sha256"][source] == h,
                    "compared different core sources " + source,
                )
        require(
            events["geometry"] == identity["geometry"]["elaborated"],
            "observed geometry differs",
        )
        n = events["total"]
        require(
            n["cycles"] == int(run["metrics"]["cycles"])
            and n["instructions"] == int(run["metrics"]["instructions"]),
            "cycle window mismatch",
        )
        measured.append(
            {
                "policy": label,
                "repeat_gate": "NOT_REQUIRED_FOR_THIS_JOIN",
                "hardware": hw,
                "dcache_kib": kib,
                "clock_ns": 25,
                "added_ram_cycles": 0,
                "cycles": n["cycles"],
                "retired": n["instructions"],
                "elf_sha256": run["elf_sha256"],
                "hardware_sha256": row["hardware_sha256"],
                "simulator_sha256": run["simulator_sha256"],
                "rtl_receipt": str(p.relative_to(base)),
                "rtl_receipt_sha256": digest(p.read_bytes()),
                "area_status": row["status"],
                "area": row["area"],
                "synthesis_job": row["job_id"],
            }
        )

    add("B1", "B0", 16, "stage-1/receipts/B1/run.json")
    for kib in [8, 16, 32, 64]:
        add("2x4", "X4", kib, f"stage-2/receipts/X5-d{kib}k-w4-l64/runs/run.json")
    for policy, attempt in [("4x2", "local-global-a01"), ("mixed", "local-mixed-a01")]:
        add(policy, "X4", 16, f"stage-4/full-rtl/{attempt}/runs/run.json")
    if integration is not None:
        cross = integration / "results/experiments/post-x5"
        index = cross / "integration-5-8"
        geometry = read(index / "geometry_identity.json")
        for g in geometry["geometry_inputs"]:
            proof = RESULTS / "inputs" / f'X4-d{g["dcache_kib"]}k-w4-l64.json'
            require(
                g["source_header_matches"] == 211
                and g["cad_inputs_json_sha256"] == digest(proof.read_bytes())
                and g["cad_source_set_sha256"] == read(proof)["hardware_sha256"]
                and g["active_config_sha256"] == read(proof)["configuration_sha256"],
                "synthesizable hardware bridge mismatch",
            )
        stage5 = read(cross / "stage-5/selection.json")
        require(stage5["status"] == "PASS", "Stage 5 selection pending review")
        # Stage 2's standalone 4 KiB reference is outside the twelve factorial cells.
        adopted = [
            r
            for r in stage5["all_cells"].values()
            if r["capacity_kib"] in (8, 16, 32, 64)
        ]
        require(len(adopted) == 12, "incomplete factorial")
        measured[:] = [r for r in measured if r["hardware"] == "B0"]
        for cell in sorted(adopted, key=lambda r: (r["capacity_kib"], r["tile"])):
            receipt = integration / cell["receipt"]
            require(
                digest(receipt.read_bytes()) == cell["receipt_sha256"]
                and read(receipt)["events_sha256"] == cell["events_sha256"],
                "Stage 5 frozen receipt mismatch",
            )
            add(
                cell["tile"],
                "X4",
                cell["capacity_kib"],
                receipt.relative_to(cross),
                cross,
            )
            require(
                measured[-1]["cycles"] == cell["cycles"]
                and measured[-1]["retired"] == cell["instructions"]
                and measured[-1]["elf_sha256"] == cell["elf_sha256"],
                "Stage 5 joined numerical mismatch",
            )
        stage6 = read(cross / "stage-6/schedule_selection.json")
        review = read(RESULTS / "receipts/stage6-full-review.json")
        require(
            review["status"] == "PASS"
            and stage6["hardware_changed"] is False
            and review["selection_sha256"]
            == digest((cross / "stage-6/schedule_selection.json").read_bytes()),
            "Stage 6 selection has changed since independent review",
        )
        for attempt, label in [
            ("S4-a01", "S4 mixed"),
            ("layer-a01", "scheduled mixed"),
        ]:
            add(label, "X4", 16, f"stage-6/full-rtl/{attempt}/runs/run.json", cross)
            if label == "scheduled mixed":
                measured[-1]["repeat_gate"] = "PASS"
            require(
                measured[-1]["cycles"] == review["whole_model"][attempt]["cycles"]
                and measured[-1]["elf_sha256"]
                == review["whole_model"][attempt]["elf_sha256"],
                "Stage 6 joined numerical mismatch",
            )
        for entry in read(index / "figure_receipts.json"):
            if (
                entry["software"] != "Scheduled mixed"
                or int(entry["delay"]) != 0
                or int(entry["dcache_kib"]) == 16
            ):
                continue
            k = int(entry["dcache_kib"])
            receipt = integration / entry["receipt"]
            bridge = verify_scheduled_bridge(receipt, cross, stage5, stage6, k)
            add("scheduled mixed", "X4", k, receipt.relative_to(cross), cross)
            measured[-1]["repeat_gate"] = bridge["status"]
            if bridge["status"] != "PASS":
                measured[-1]["area"] = None
                measured[-1]["area_status"] = "PENDING_REPEAT"
            require(
                measured[-1]["elf_sha256"] == review["selected"]["elf_sha256"]
                and measured[-1]["retired"] == review["selected"]["retired"],
                "scheduled same-ELF bridge mismatch",
            )
        require(
            len({(r["policy"], r["dcache_kib"]) for r in measured}) == len(measured),
            "duplicate cost/performance join",
        )
    for refkey in ("X5", "B1"):
        ref = next(
            r
            for r in measured
            if r["dcache_kib"] == 16
            and r["policy"] == ("2x4" if refkey == "X5" else "B1")
        )
        for r in measured:
            relative = Decimal(ref["cycles"]) / r["cycles"]
            r["speedup_vs_" + refkey] = str(relative)
            r["area_ratio_vs_" + refkey] = r["throughput_per_area_vs_" + refkey] = None
            if r["area"] is not None:
                a = Decimal(r["area"]) / Decimal(ref["area"])
                r["area_ratio_vs_" + refkey] = str(a)
                r["throughput_per_area_vs_" + refkey] = str(relative / a)
    for r in measured:
        r["pareto_among_qualified"] = None
        if r["area"] is not None:
            a = Decimal(r["area"])
            r["pareto_among_qualified"] = not any(
                q["area"] is not None
                and Decimal(q["area"]) <= a
                and q["cycles"] <= r["cycles"]
                and (Decimal(q["area"]) < a or q["cycles"] < r["cycles"])
                for q in measured
            )
    write_table(RESULTS / "performance_area.csv", measured)
    return measured


def break_even(rows):
    """For two measured cycle counts, solve equal-throughput-per-area algebraically."""
    index = {(r["policy"], r["dcache_kib"]): r for r in rows}
    pairs = [
        (r, c)
        for r in [("2x4", 16), ("mixed", 16), ("scheduled mixed", 16), ("mixed", 8)]
        for c in [("2x4", 64), ("mixed", 64), ("scheduled mixed", 64)]
        if r in index and c in index
    ]
    out = []
    for a, b in pairs:
        ref, cand = index[a], index[b]
        ratio = Decimal(ref["cycles"]) / Decimal(cand["cycles"])
        both = ref["area"] and cand["area"]
        actual = Decimal(cand["area"]) / Decimal(ref["area"]) if both else None
        out.append(
            {
                "reference_policy": a[0],
                "reference_kib": a[1],
                "candidate_policy": b[0],
                "candidate_kib": b[1],
                "reference_cycles": ref["cycles"],
                "candidate_cycles": cand["cycles"],
                "same_elf": ref["elf_sha256"] == cand["elf_sha256"],
                "break_even_candidate_over_reference_area": str(ratio),
                "equal_throughput_per_area_candidate_area": (
                    str(Decimal(ref["area"]) * ratio) if ref["area"] else None
                ),
                "measured_candidate_over_reference_area": actual,
                "candidate_higher_throughput_per_area": (
                    (actual < ratio) if actual is not None else None
                ),
            }
        )
    write_table(RESULTS / "area_break_even.csv", out)


def conditional_time(rows):
    """Evaluate each qualified solution at the period for which it was actually mapped."""
    with (RESULTS / "cache_synthesis.csv").open() as f:
        jobs = list(csv.DictReader(f))
    with (RESULTS / "timing_sweep.csv").open() as f:
        jobs.extend(r for r in csv.DictReader(f) if Decimal(r["clock_ns"]) != 25)
    passing = [j for j in jobs if j["status"] == "PASS"]
    require(
        len({j["job_id"] for j in passing}) == len(passing), "duplicate clock solution"
    )
    baseline = next(r for r in rows if r["policy"] == "2x4" and r["dcache_kib"] == 16)
    best_period = min(
        Decimal(j["clock_ns"])
        for j in passing
        if j["hardware"] == "X4" and int(j["dcache_kib"]) == 16
    )
    timed = []
    for row in rows:
        if row["repeat_gate"] == "PENDING_REPEAT":
            continue
        for j in passing:
            if row["hardware_sha256"] != j["hardware_sha256"]:
                continue
            period = Decimal(j["clock_ns"])
            c = row["cycles"]
            elapsed = c * period
            timed.append(
                {
                    "policy": row["policy"],
                    "hardware": row["hardware"],
                    "dcache_kib": row["dcache_kib"],
                    "cycles": c,
                    "period_ns": str(period),
                    "conditional_time_ns": str(elapsed),
                    "time_speedup_vs_original_X5_at_25ns": str(
                        Decimal(baseline["cycles"]) * 25 / elapsed
                    ),
                    "original_X5_tightest_tested_period_ns": str(best_period),
                    "time_speedup_vs_original_X5_at_tightest_tested_period": str(
                        Decimal(baseline["cycles"]) * best_period / elapsed
                    ),
                    "mapped_area_at_period": j["area"],
                    "slack_ns_at_period": j["slack_ns"],
                    "job_id": j["job_id"],
                    "hardware_sha256": row["hardware_sha256"],
                    "elf_sha256": row["elf_sha256"],
                    "rtl_receipt_sha256": row["rtl_receipt_sha256"],
                }
            )
    write_table(RESULTS / "conditional_timing.csv", timed)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", type=Path, required=True)
    cli.add_argument("--attempt", type=Path, default=BUILD / "a01")
    cli.add_argument(
        "--integration",
        type=Path,
        help="Reviewed integration worktree with Stage 5, 6 and zero-delay bridge receipts",
    )
    args = cli.parse_args()
    rows = performance(
        synthesis(args.archive.resolve(), args.attempt.resolve()),
        args.integration.resolve() if args.integration else None,
    )

    conditional_time(rows)
    break_even(rows)
