"""Seal compact Stage 6 records with their hardware, software and cohort identities."""

import platform
import shutil

from study import ROOT
from evidence import RESULTS, WORK, digest, read, write
from check import check


def main():
    check()
    selected = read(RESULTS / "schedule_selection.json")
    test = RESULTS / "tests"
    for name in (
        "compiler-regressions-a01.log",
        "compiler-supplemental-a01.log",
        "accumulator-a01.log",
    ):
        shutil.copyfile(WORK / name, test / name)
    board = read(WORK / "soc/build.json")
    write(RESULTS / "replay-hardware.json", board)
    baseline = read(RESULTS / "full-rtl/mixed-s0-a01/runs/run.json")
    raw = ROOT / "results/experiments/post-x5"
    index = []
    for p in sorted((RESULTS / "replay").glob("*/*/receipt.json")):
        rec = read(p)
        index.append(
            dict(
                type="complete-node replay",
                software=p.parent.parent.name,
                batch=p.parent.name,
                status=rec["state"],
                cycles=None,
                receipt=str(p.relative_to(RESULTS)),
                elf_sha256=rec["elf_sha256"],
                events_sha256=rec["events_sha256"],
                nodes=rec["nodes"],
                wall_seconds=rec["wall_seconds"],
            )
        )
    for p in sorted((RESULTS / "full-rtl").glob("*/validation.json")):
        rec = read(p)
        index.append(
            dict(
                type="full inference",
                software=rec["software"],
                attempt=p.parent.name,
                status=rec["status"],
                cycles=rec["cycles"],
                receipt=str(p.relative_to(RESULTS)),
                elf_sha256=read(p.parent / "runs/run.json")["elf_sha256"],
                events_sha256=rec["events_sha256"],
                instructions=rec["instructions"],
                wall_seconds=read(p.parent / "runs/run.json")["wall_seconds"],
            )
        )
    for label in ("S1", "S2", "S3"):
        index.append(
            dict(
                type="full inference",
                software=label,
                status="SKIPPED",
                cycles=None,
                reason=(
                    "Did not win all-node global ranking"
                    if label == "S3"
                    else "Did not place in the two lowest-cycle distinct screening schedules"
                ),
            )
        )
    for label in ("S1", "S2"):
        index.append(
            dict(
                type="remaining 19 replay nodes",
                software=label,
                status="SKIPPED",
                cycles=None,
                reason="Ranked behind S4 and S3 on the 13 screened pointwise nodes",
            )
        )
    write(
        RESULTS / "run_index.json",
        dict(schema_version=1, status="PASS", measurements=index),
    )
    builds = {}
    for fp in sorted((RESULTS / "software").iterdir()):
        build = read(fp / "rv64/build.json")
        profile = read(fp / "spike/manifest.json")
        builds[fp.name] = dict(
            compiler=build["compiler"],
            compiler_sha256=build["compiler_binary_sha256"],
            entry=profile["boundaries"]["root"],
            capture_id=digest(fp / "spike/manifest.json"),
            elf_sha256=build["binary_sha256"],
            identity=str((fp / "elf-identity.json").relative_to(RESULTS)),
            link_map=str((fp / "rv64/a0.map.gz").relative_to(RESULTS)),
            generation_manifest_sha256=digest(fp / "manifest.json"),
        )
    write(
        RESULTS / "run_manifest.json",
        dict(
            schema_version=1,
            stage=6,
            status="PASS",
            priority=2,
            agent={
                "id": "/root/load_schedule",
                "requested_model": "gpt-6.2-astra",
                "requested_reasoning_effort": "high",
                "dispatch_model": "gpt-6.2-astra",
                "dispatch_reasoning_effort": "high",
                "start_status": "dispatched; verified exact retained mixed ELF and simulator before first run",
                "end_status": "independent cohort complete; reviewed separately",
            },
            baseline_revision="f189906926d1acc5fccc17016f5647647634f4c3",
            host=platform.platform(),
            reference="Stage 4 frozen mixed 16 KiB D-cache; original 2x4 production control unchanged",
            seed=1,
            input_sha256="656c4935ee43649bf2d57b7b82e4394ea1c9a528b6c0c63148b8c787362d976b",
            output_sha256=selected["canonical_output_sha256"],
            reference_retirements=166985509,
            full_model_macs=385187552,
            pointwise_macs=338537472,
            pointwise_nodes=32,
            geometry=read(RESULTS / "full-rtl/mixed-s0-a01/runs/events.json")[
                "geometry"
            ],
            wally_revision=baseline["integration"]["wally_revision"],
            hardware_sources=baseline["integration"],
            verilator=baseline["verilator"],
            reference_verilator_revision="24b2ac24c721fdad89bba75a492e02c6aa63f32e",
            full_simulator_sha256=baseline["simulator_sha256"],
            replay_simulator_sha256=board["sha256"],
            event_dictionary_sha256=digest(raw / "stage-1/event_dictionary.json"),
            historical_stage4_mixed_validation=digest(
                raw / "stage-4/full-rtl/local-mixed-a01/validation.json"
            ),
            scheduling_generator_revisions={
                "S1_S2": "3b32b7c",
                "S3_S4": "998922d",
            },
            builds=builds,
            full_measured_boundary="committed M-stage invocation entry inclusive to caller return site exclusive",
            cpu_limit={"RTL_build_jobs": 4, "simulation_processes": 2},
            hardware_changes="none",
            accepted_full_policy=selected["choice"],
            selection_receipt_sha256=digest(RESULTS / "schedule_selection.json"),
            tests={
                "compiler_tests": 69,
                "supplemental_compiler_tests": 13,
                "evidence_directory": "tests",
                "golden_cases": 8,
                "softmax_limitation": "zero_point retains its expected failure after 62 compared arrays",
            },
            review={
                "status": "PASS",
                "reviewer": "/root/matched_synthesis",
                "receipt": "reviews/stage-6-by-stage-8.json",
                "sha256": digest(RESULTS / "reviews/stage-6-by-stage-8.json"),
            },
            integrated_status="independent cohort only",
        ),
    )
    files = sorted(
        p for p in RESULTS.rglob("*") if p.is_file() and p.name != "SHA256SUMS"
    )
    (RESULTS / "SHA256SUMS").write_text(
        "".join(f"{digest(p)}  {p.relative_to(RESULTS)}\n" for p in files)
    )


if __name__ == "__main__":
    main()
