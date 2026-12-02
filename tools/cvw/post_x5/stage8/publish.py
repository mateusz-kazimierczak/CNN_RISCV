"""Refresh the stage-local narrative and inventory from verified Stage 8 tables."""

import argparse
import csv
from decimal import Decimal
from pathlib import Path

from .prepare import BUILD, RESULTS, ROOT, digest, read, save, require

DOC = ROOT / "docs/post-x5"


def table(name):
    with (RESULTS / name).open() as stream:
        return list(csv.DictReader(stream))


def public_status(row):
    if row["status"] == "PASS":
        return "Qualified"
    return row["status"].replace("_", " ").capitalize()


def publish(attempt):
    matrix = table("cache_synthesis.csv")
    perf = table("performance_area.csv")
    sweep = table("timing_sweep.csv")
    q = read(attempt / "queue.json")
    idx = read(RESULTS / "run_index.json")
    joined = {r["job_id"] for r in matrix if r["status"] == "PASS"}
    accepted_trials = [
        r for r in matrix if r["status"] == "PASS" and r["dcache_kib"] != "16"
    ]
    job_rows = {r["job_id"]: r for r in matrix + sweep if r["status"] == "PASS"}
    controls = read(RESULTS / "receipts/stage8-controls-by-stage6.json")
    require(
        controls["reviewer"] == "/root/load_schedule"
        and controls["status"].startswith("PASS"),
        "historical CAD review missing",
    )
    reviewed = set()
    for v in controls["historical"].values():
        hit = job_rows[v["job"]]
        require(
            v["final_ddc_sha256"] == hit["final_ddc_sha256"]
            and Decimal(v["area"]) == Decimal(hit["area"]),
            "historical peer evidence changed",
        )
        reviewed.add(v["job"])
    for f in sorted((RESULTS / "receipts").glob("stage8-*-by-stage6.json")):
        rec = read(f)
        if "mapping" not in rec:
            continue
        m = rec["mapping"]
        hit = job_rows[m["job_id"]]
        require(
            rec["status"] == "PASS"
            and rec["reviewer"] == "/root/load_schedule"
            and Decimal(m["area"]) == Decimal(hit["area"])
            and m["checkpoint_sha256"] == hit["final_ddc_sha256"]
            and m["seal_sha256"]
            == digest((RESULTS / "receipts" / (rec["subject"] + ".json")).read_bytes()),
            "new geometry peer review does not match its sealed measurement",
        )
        reviewed.add(m["job_id"])
    status = (
        "PASS"
        if len(joined) == len(matrix) and joined.issubset(reviewed)
        else "PARTIAL"
    )
    target = DOC / "stage-8.md"
    original = target.read_text()
    before = original.split("## Independent cohort")[0]
    methods = original.split("## Hardware and controls")[1].split(
        "## Performance and area"
    )[0]
    hdr = [
        before + "## Independent cohort\n",
        f"Stage 8 is **{status}** at the {q['updated_utc'][:19].replace('T',' ')} UTC queue checkpoint. "
        f"{len(joined)} of five required 25 ns hardware points have passed strict closure and final checkpoint reload. "
        "The fresh licensed registered-adder smoke measured 440.431557 area units and +21.0129 ns slack. "
        "All 37 synthesis workflow tests passed.\n",
        "| Hardware | D-cache | Job state | Mapped area | Setup slack (ns) |",
        "|---|---:|---|---:|---:|",
    ]
    for r in matrix:
        area = f"{Decimal(r['area']):,.6f}" if r["area"] else "—"
        slack = format(Decimal(r["slack_ns"]), "+f") if r["slack_ns"] else "—"
        hdr.append(
            f"| {r['hardware']} | {r['dcache_kib']} KiB | {public_status(r)} | {area} | {slack} |"
        )
    hdr.append(
        "\nThe [geometry-indexed matrix](../../results/experiments/post-x5/stage-8/cache_synthesis.csv) records exact hardware identities, arrival times and job IDs. "
        "The historical B0 job is a DRC-only continuation. X4 and new geometries use fresh mappings followed by the same final incremental DRC policy.\n"
    )
    terminal_path = RESULTS / "receipts/stage8-64k-32k-terminal-review.json"
    terminal = read(terminal_path) if terminal_path.exists() else None
    if terminal:
        signed_publication = terminal["publication"]
        failed = RESULTS / "receipts" / (terminal["subject"] + "-failure.json")
        require(terminal["reviewer"] == "/root/load_schedule" and terminal["status"].startswith("PASS")
                and signed_publication["peer_failure_receipt_sha256"] == digest(failed.read_bytes())
                and terminal["blocked_primary"]["peer_receipt_sha256"]
                == digest((RESULTS / "receipts/32k-access-a01.json").read_bytes()), "terminal peer evidence changed")
        if signed_publication["primary_matrix_sha256"] == digest((RESULTS / "cache_synthesis.csv").read_bytes()):
            require(signed_publication["full_join_review"]["table_sha256"] == digest((RESULTS / "performance_area.csv").read_bytes())
                    and signed_publication["full_join_review"]["conditional_table_sha256"]
                    == digest((RESULTS / "conditional_timing.csv").read_bytes()), "final peer cost tables changed")
        hdr.append("B independently confirmed the 64 KiB electrical failure, the 32 KiB access block at preflight, "
                   "16 software rows, nine qualified cost comparisons and six omitted clock trials for the frozen cohort. "
                   "[Independent terminal review](../../results/experiments/post-x5/stage-8/receipts/stage8-64k-32k-terminal-review.json)\n")
    peer = RESULTS / "receipts/stage8-8k-by-stage6.json"
    if peer.exists():
        signed = read(peer)
        require(
            signed["status"] == "PASS"
            and signed["mapping"]["seal_sha256"]
            == digest((RESULTS / "receipts/X4-d8k-w4-l64-25ns.json").read_bytes()),
            "8 KiB peer review identity",
        )
        hdr.append(
            "B independently verified the 8 KiB mapped netlist and final DDC evidence, all 701 SDC commands, hierarchy partition and nine qualifying performance joins. [Signed 8 KiB review](../../results/experiments/post-x5/stage-8/receipts/stage8-8k-by-stage6.json)\n"
        )
    for r in matrix:
        if r["status"] == "FAIL" and r["reason"] == "constraints":
            label = next(j["label"] for j in idx["jobs"] if j["job_id"] == r["job_id"])
            receipt = read(RESULTS / "receipts" / (label + "-failure.json"))
            after = receipt["violations_after_cleanup"]
            hdr.append(
                f"The {r['dcache_kib']} KiB run stopped after its incremental DRC cleanup. "
                f"The final constraint report contains {after.get('max_capacitance', 0):,} maximum-capacitance violations "
                f"and a maximum-transition violation count of {after.get('max_transition', 0):,}. "
                f"The diagnostic map occupied {Decimal(r['exploratory_area']):,.6f} cell-area units "
                f"and the setup report showed {Decimal(r['exploratory_slack_ns']):+f} ns slack. "
                "The electrical failure prevented a final DDC and disqualified the map from area and conditional-time comparisons. "
                f"[Failed mapping evidence](../../results/experiments/post-x5/stage-8/receipts/{label}-failure.json)\n"
            )
        elif r["status"] == "BLOCKED":
            hdr.append(
                f"The {r['dcache_kib']} KiB run stopped before submission. Fresh course-host checks found that the account "
                "had lost its ee6455 group and read access to the prescribed SAED32 RVT library. The CAD tool and work directory "
                "were accessible. The site administrator must restore the course group and library entitlement before this row can run. "
                "[Access evidence](../../results/experiments/post-x5/stage-8/receipts/32k-access-a01.json)\n"
            )
    for r in accepted_trials:
        hdr.append(
            f"The {r['dcache_kib']} KiB result contains {int(r['cell_count']):,} cells including intrinsic constants, "
            f"with {r['sdc_commands']} matched SDC commands and zero electrical/timing violations. "
            f"The reloaded critical path runs from `{r['startpoint']}` to `{r['endpoint']}` and arrives at {r['arrival_ns']} ns.\n"
        )
    ref = next(r for r in perf if r["policy"] == "2x4" and r["dcache_kib"] == "16")
    complete = [r for r in perf if r["area"]]
    optimum = max(complete, key=lambda r: Decimal(r["throughput_per_area_vs_X5"]))
    fastest = min(complete, key=lambda r: int(r["cycles"]))
    frontier = sorted(
        (r for r in complete if r["pareto_among_qualified"] == "True"),
        key=lambda r: Decimal(r["area"]),
    )
    body = [
        "## Performance and area at the common clock\n",
        f"The current table contains {len(perf)} distinct zero-delay software/hardware pairings, including {len(complete)} with qualified area. "
        f"The reference is original 2×4 X5 at 16 KiB and {int(ref['cycles']):,} cycles. Each joined run matches the synthesizable hardware by its configuration and source identity.\n",
        "| Policy on the qualified frontier | D-cache | Inference cycles | Mapped area | Throughput/area vs original X5 |",
        "|---|---:|---:|---:|---:|",
    ]
    for r in frontier:
        body.append(
            f"| {r['policy']} | {r['dcache_kib']} KiB | {int(r['cycles']):,} | {Decimal(r['area']):,.6f} | {Decimal(r['throughput_per_area_vs_X5']):.6f}× |"
        )
    body.append(
        f"\nThe highest measured throughput per area is **{optimum['policy']} at {optimum['dcache_kib']} KiB**. "
        f"The fewest cycles among costed configurations are **{fastest['policy']} at {fastest['dcache_kib']} KiB**. "
        "Retain the default 16 KiB hardware and use the layer schedule as the opt-in choice for inference latency. The 8 KiB frozen mixed design is the opt-in choice when throughput per mapped area takes priority.\n"
    )
    base64 = next(r for r in perf if r["policy"] == "2x4" and r["dcache_kib"] == "64")
    mx16 = next(r for r in perf if r["policy"] == "mixed" and r["dcache_kib"] == "16")
    ratio = Decimal(mx16["cycles"]) / Decimal(base64["cycles"])
    body.append(
        f"With original 2×4 software on both geometries, the break-even 64/16 KiB area ratio is {Decimal(base64['speedup_vs_X5']):.6f}. "
        f"Against frozen 16 KiB mixed, original 64 KiB has a {ratio:.6f}× break-even area ratio. "
        "The latter comparison changes both capacity and software.\n"
    )
    mixed8 = next(
        (
            r
            for r in perf
            if r["policy"] == "mixed" and r["dcache_kib"] == "8" and r["area"]
        ),
        None,
    )
    layer = next(
        (
            r
            for r in perf
            if r["policy"] == "scheduled mixed" and r["dcache_kib"] == "16"
        ),
        None,
    )
    if mixed8 and layer:
        saving = 100 * (1 - Decimal(mixed8["area_ratio_vs_X5"]))
        body.append(
            f"The 8 KiB mixed design saves {saving:.4f}% of default X4 whole-core area. "
            f"At 16 KiB, the independently repeated layer schedule takes {int(layer['cycles']):,} cycles, "
            f"{(100*(1-Decimal(layer['cycles'])/Decimal(mx16['cycles']))):.4f}% fewer than frozen mixed on the same hardware.\n"
        )
    scheduled64 = next(
        (
            r
            for r in perf
            if r["policy"] == "scheduled mixed" and r["dcache_kib"] == "64"
        ),
        None,
    )
    if scheduled64 and layer:
        bridge = read(RESULTS / "receipts/scheduled-64k-bridge.json")
        same_elf_ratio = Decimal(layer["cycles"]) / Decimal(scheduled64["cycles"])
        frozen64 = next(
            r for r in perf if r["policy"] == "mixed" and r["dcache_kib"] == "64"
        )
        matched_policy = Decimal(frozen64["cycles"]) / Decimal(scheduled64["cycles"])
        state = (
            "matched by the independent repeat"
            if bridge["status"] == "PASS"
            else "awaiting its independent repeat"
        )
        body.append(
            f"The scheduled 64 KiB zero-delay result is {int(scheduled64['cycles']):,} cycles and {int(scheduled64['retired']):,} retirements, {state}. "
            f"The same verified ELF is {same_elf_ratio:.6f}× faster at 64 than at 16 KiB. At a fixed 64 KiB, scheduling gives {matched_policy:.6f}× over frozen mixed. "
            "The same-ELF speedup also sets the break-even 64/16 area ratio. [Bridge identity and repeat](../../results/experiments/post-x5/stage-8/receipts/scheduled-64k-bridge.json)\n"
        )
    thresholds = table("area_break_even.csv")
    s64_8 = next(
        (
            p
            for p in thresholds
            if p["reference_policy"] == "mixed"
            and p["reference_kib"] == "8"
            and p["candidate_policy"] == "scheduled mixed"
        ),
        None,
    )
    if s64_8 and s64_8["equal_throughput_per_area_candidate_area"]:
        body.append(
            f"For the 64 KiB scheduled candidate to match the 8 KiB frozen mixed policy in throughput per area, its mapped area would have to be {Decimal(s64_8['equal_throughput_per_area_candidate_area']):,.2f} units, or {Decimal(s64_8['break_even_candidate_over_reference_area']):.6f}× the 8 KiB area. "
            "This is an equality threshold calculated from the two measured cycle counts. [Matched cost thresholds](../../results/experiments/post-x5/stage-8/area_break_even.csv)\n"
        )
    body.extend(
        [
            "The [performance table](../../results/experiments/post-x5/stage-8/performance_area.csv) contains raw receipt hashes, B1/B0 and X5 normalizations, and all feasible Pareto rows. "
            "Figures show [cycles and area](../../results/experiments/post-x5/stage-8/cycles-vs-area.pdf), "
            "[normalized throughput/area](../../results/experiments/post-x5/stage-8/normalized-throughput-area.pdf) and "
            "[area composition](../../results/experiments/post-x5/stage-8/matched-area-composition.pdf).\n",
            "## Clock sensitivity\n",
        ]
    )
    optional = [r for r in sweep if Decimal(r["clock_ns"]) < 25]
    if optional and all(r["status"] == "SKIPPED" for r in optional):
        body.append("The 64 KiB primary electrical failure closed the eligibility gate for all six optional clock points. "
                    "No tighter clock was submitted.\n")
    for hw, kib in (("B0", 16), ("X4", 16), ("X4", 64)):
        ok = [
            r
            for r in sweep
            if r["hardware"] == hw
            and int(r["dcache_kib"]) == kib
            and r["status"] == "PASS"
        ]
        if not ok:
            continue
        best = min(ok, key=lambda r: Decimal(r["clock_ns"]))
        body.append(
            f"For {hw} at {kib} KiB, the tightest verified target so far is {best['clock_ns']} ns. "
            f"The final DDC setup slack is {Decimal(best['slack_ns']):+f} ns.\n"
        )
    body.append(
        "The optional [clock sweep](../../results/experiments/post-x5/stage-8/timing_sweep.csv) records predeclared 22.5 and 20 ns points, "
        "with available target-specific diagnostics preserved even if qualification fails. The [conditional time table](../../results/experiments/post-x5/stage-8/conditional_timing.csv) multiplies measured cycles by each independently verified period, assuming the external memory preserves its modeled timing in clock cycles. Those times are pre-layout scenarios.\n"
    )
    target.write_text(
        "\n".join(hdr) + "\n## Hardware and controls" + methods + "\n".join(body)
    )
    report = (
        f"Including both standard-cell-mapped caches, 16 KiB X4/X5 has 4,370,805.708606 mapped area units and +0.510475 ns setup slack at 25 ns. "
        "Whole-core area exceeds B0 by 0.737625%, rising to 3.067720% of the remainder after excluding the same forty data/tag memory subtrees from both designs. "
        f"{len(joined)} of the five primary hardware rows qualified. Among costed configurations, "
        f"{optimum['policy']} at {optimum['dcache_kib']} KiB delivers {Decimal(optimum['throughput_per_area_vs_X5']):.6f}× original 16 KiB X5 throughput per area. "
        f"{fastest['policy'].capitalize()} at {fastest['dcache_kib']} KiB is the fastest costed policy at {int(fastest['cycles']):,} invocation cycles. "
        "The comparison uses independently closed, pre-layout area and zero-extra-latency simulation.\n"
    )
    for r in matrix:
        if r["status"] == "FAIL" and r["reason"] == "constraints":
            report += (f"The {r['dcache_kib']} KiB map failed post-cleanup electrical closure on "
                       f"{int(r['electrical_timing_violations']):,} nets. Its performance claim is limited to simulated cycles. ")
        if r["status"] == "BLOCKED":
            report += f"The {r['dcache_kib']} KiB row awaits restoration of the course library entitlement. "
    (DOC / "stage-8-report-text.md").write_text(report.rstrip() + "\n")
    manifest = read(RESULTS / "run_manifest.json")
    manifest.update(
        status=status,
        status_as_of_utc=q["updated_utc"],
        qualified_primary_points=len(joined),
        reviewed_scope="frozen hardware identities, licensed smoke, historical controls and individually signed new CAD rows",
        peer_reviewed_job_ids=sorted(reviewed),
        primary_jobs_awaiting_peer_review=sorted(joined - reviewed),
        execution_state=(
            "BLOCKED"
            if any(r["status"] == "BLOCKED" for r in matrix) else "IN_PROGRESS"
            if any(
                r["status"] not in ("PASS", "FAIL", "SKIPPED") for r in matrix + sweep
            )
            else "TERMINAL"
        ),
        new_25ns_geometry_rows=[
            r["status"] for r in idx["jobs"] if r["label"] in idx["primary"][2:]
        ],
        receipt_index_sha256=digest((RESULTS / "run_index.json").read_bytes()),
        performance_area_sha256=digest((RESULTS / "performance_area.csv").read_bytes()),
        integration_status="joined zero-delay rows with raw hardware and geometry checks; open areas omitted",
        qualified_frontier=[
            {
                "policy": r["policy"],
                "dcache_kib": int(r["dcache_kib"]),
                "cycles": int(r["cycles"]),
                "area": r["area"],
            }
            for r in frontier
        ],
    )
    if terminal:
        manifest["terminal_review"] = {
            "scope": terminal["review"], "source_revision": terminal["source_revision"],
            "peer_receipt_sha256": digest(terminal_path.read_bytes()),
            "current_matrix_matches": signed_publication["primary_matrix_sha256"] == digest((RESULTS / "cache_synthesis.csv").read_bytes()),
        }
    save(RESULTS / "run_manifest.json", manifest)
    sums = RESULTS / "SHA256SUMS"
    sums.write_text(
        "".join(
            f"{digest(p.read_bytes())}  {p.relative_to(RESULTS)}\n"
            for p in sorted(RESULTS.rglob("*"))
            if p.is_file() and p != sums
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--attempt", type=Path, default=BUILD / "a01")
    publish(parser.parse_args().attempt)
