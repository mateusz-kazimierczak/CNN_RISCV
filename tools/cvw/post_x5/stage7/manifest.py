"""Bind hardware, workload, raw evidence and checksums after independent review."""

import argparse
from pathlib import Path
import tarfile
from hashlib import sha256
from build import digest, read, require, save
from verify import OUT, ROOT, verify_fixture_set, verify_run
from collect import collect, COHORTS, LEVELS

START = "f189906926d1acc5fccc17016f5647647634f4c3"
MEASURED_SOURCES = "531baade29352ec386278351e8c849860752bd6d"


def freeze(include_peer):
    hardware = read(OUT / "host_environment.json")
    fixtures = [
        r
        for core, cap in [("B1", 16), ("X5", 16), ("X5", 64)]
        for d in LEVELS
        for r in verify_fixture_set(core, cap, d)
    ]
    sw = read(OUT / "workloads.json")
    rows = [r for r in collect() if r["status"] == "PASS"]
    index = read(OUT / "run_index.json")
    complete = index["status"] == "PASS"
    reviewed = False
    if include_peer:
        peer = read(OUT / "tests/full-peer-review.json")
        require(
            complete
            and peer["status"] == "PASS"
            and peer["checked_cells"] == len(rows) == 16
            and peer["raw_attempts"] == 17
            and peer["verified_operator_rows"] == len(rows) * 64
            and all(
                peer["verified_cycle_matrix"][f"{r['policy']}-{r['dcache_kib']}"][
                    str(r["extra_ram_wait_cycles"])
                ]
                == r["cycles"]
                for r in rows
            )
            and peer["repeats"][0]["events_sha256"]
            == read(OUT / "receipts/mixed-k16-l20-a02/validation.json")[
                "events_sha256"
            ],
            "independent review does not match the complete raw matrix",
        )
        reviewed = True
    sources = {}
    for f, sha in hardware["source_files"].items():
        p = "tools/cvw/post_x5/stage7/" + Path(f).name
        with tarfile.open(OUT / "measured-runner-sources.tar.gz", "r:gz") as archive:
            blob = archive.extractfile(Path(f).name).read()
        require(
            sha256(blob).hexdigest() == sha,
            "measured source differs from archived commit",
        )
        sources[f] = dict(path=p, sha256=sha)
    require(
        digest(OUT / "event_dictionary.json")
        == digest(OUT.parent / "stage-1/event_dictionary.json"),
        "event dictionary identity",
    )
    records = {
        p.parent.name: read(p) for p in (OUT / "receipts").glob("*/validation.json")
    }
    controls = [
        dict(
            policy=p,
            dcache_kib=k,
            elf_sha256=sw[p]["elf_sha256"],
            capture_id=sw[p]["capture_id"],
            measurements=[
                records.get(f"{p}-k{k}-l{d}-a01", {"status": "PENDING", "delay": d})
                for d in LEVELS
            ],
        )
        for p, k in COHORTS
    ]
    source_status = "PASS" if complete and reviewed else "PARTIAL"
    manifest = dict(
        stage=7,
        status=source_status,
        starting_revision=START,
        measured_sources_commit=MEASURED_SOURCES,
        measured_host_source_inventory=sources,
        measured_source_archive_sha256=digest(OUT / "measured-runner-sources.tar.gz"),
        latest_tool_sources={
            p.name: digest(p) for p in sorted(Path(__file__).parent.glob("*.py"))
        },
        agent=dict(
            id="/root/memory_latency",
            requested_model="gpt-6.2-astra",
            requested_reasoning_effort="high",
            dispatch_model="gpt-6.2-astra",
            dispatch_reasoning_effort="high",
            selector_status="confirmed by orchestrator dispatch receipt",
            independent_runtime_introspection="unavailable",
            start_status="DISPATCHED",
            end_status=source_status,
        ),
        independent_cohort_status=source_status,
        raw_matrix_status=index["status"],
        independent_reviewer_status="PASS" if reviewed else "PENDING",
        independent_reviewer=peer["reviewer"] if reviewed else None,
        reviewed_matrix_commit=peer["reviewed_stage7_commit"] if reviewed else None,
        peer_receipt_sha256=(
            digest(OUT / "tests/full-peer-review.json") if reviewed else None
        ),
        integration_status="published separately by the orchestrator",
        fixed_cohorts=controls,
        expected_nominal_rows=16,
        accepted_nominal_rows=len(rows),
        accepted_fixture_rows=len(fixtures),
        total_fixture_beats=sum(
            r["fixture_whole_read_beats"] + r["fixture_whole_write_beats"]
            for r in fixtures
        ),
        repeat=records.get("mixed-k16-l20-a02", {"status": "PENDING"}),
        host_environment_sha256=digest(OUT / "host_environment.json"),
        workload_manifest_sha256=digest(OUT / "workloads.json"),
        event_dictionary_sha256=digest(OUT / "event_dictionary.json"),
        input_sha256=sw["mixed"]["input_sha256"],
        output_sha256=sw["mixed"]["output_sha256"],
        execution_order="Four independent fixed rows, 0/5/10/20 per RAM beat; one additional mixed-16/L20 repeat.",
        omitted=[
            "Uncached alias fixture: configured cacheable RAM and ROM, disabled MMIO and PBMT."
        ],
        selection_policy="Retain measured fixed rows at each modeled latency. Compare the same ELF across capacity, and fixed geometry across software. No default change.",
        measurement_scope="M-stage committed entry inclusive and caller-return site exclusive; 64 top-level linked windows.",
        figure_sources=["tools/cvw/post_x5/stage7/plots.py"],
        schema_sha256=digest(OUT / "schema.json"),
    )
    save(OUT / "run_manifest.json", manifest)
    save(
        OUT / "selection.json",
        dict(
            status=source_status,
            production_default="original-X5-2x4-16KiB",
            candidate_role="sensitivity evidence only",
            native_parameter="P.RAM_LATENCY",
            considered_levels=list(LEVELS),
            basis="accepted RAM beat, reads and writes, all burst beats",
            mechanism=dict(
                fixture_rows=48,
                raw_beats=manifest["total_fixture_beats"],
                zero_event_anchors={
                    p: records[p]["events_sha256"]
                    for p in (
                        "original-k16-l0-a01",
                        "mixed-k16-l0-a01",
                        "mixed-k64-l0-a01",
                    )
                    if p in records
                },
            ),
            hardware={
                p.parent.name: {
                    "simulator_sha256": read(p)["simulator_sha256"],
                    "config_sha256": digest(p.parent / "config.vh"),
                }
                for p in sorted((OUT / "hardware").glob("*/build.json"))
            },
            repeat=manifest["repeat"],
            fixed_cohorts=controls,
            unmeasured_claims=[
                "DRAM latency",
                "prefetch speedup",
                "physical frequency",
                "area",
            ],
            rejected_alternatives=[
                "No arbitrary global stall or new hardware extension: the pinned RAM slave already has a qualified wait parameter."
            ],
            bridge="Use the matched Stage 5/6 candidate, its own zero anchor and these same qualified geometry builds.",
        ),
    )
    (OUT / "SHA256SUMS").write_text(
        "".join(
            f"{digest(f)}  {f.relative_to(OUT)}\n"
            for f in sorted(OUT.rglob("*"))
            if f.is_file() and f.name != "SHA256SUMS"
        )
    )
    return manifest


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--peer-reviewed", action="store_true")
    a = p.parse_args()
    m = freeze(a.peer_reviewed)
    print(m["status"], m["accepted_nominal_rows"], m["accepted_fixture_rows"])
