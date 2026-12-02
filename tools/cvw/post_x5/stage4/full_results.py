"""Join verified full-model evidence to the frozen compiler policy."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from tools.cvw.post_x5.stage4.collect import (
    WORK,
    OUT,
    digest,
    pointwise,
    read,
    require,
    table,
)


def collect(directories):
    policy = read(OUT / "tile_selection.json")
    nodes = pointwise(read(WORK / "2x4/kernel_plan.json"))
    rows = []
    units = []
    reference = None
    for arg in directories:
        path = Path(arg)
        record = read(path / "validation.json")
        require(record["status"] == "PASS", "invalid full-model receipt")
        if reference is None:
            require(
                record["variant"] == "2x4"
                and record["cycles"] == 239303116
                and record["instructions"] == 167729178,
                "wrong baseline",
            )
            reference = record
        require(
            record["simulator_sha256"] == reference["simulator_sha256"],
            "simulator differs",
        )
        events_path = path / "runs/events.json"
        require(digest(events_path) == record["events_sha256"], "events receipt drift")
        output_hash = digest(path / "runs/output.bin")
        require(
            output_hash
            == read(ROOT / "tools/cvw/x5_workloads.json")["expected_output_sha256"],
            "output drift",
        )
        variant = record["variant"]
        model = WORK / variant
        require((model / "verification.json").is_file(), "missing software gates")
        index = read(model / "full-summary/summary.json")
        require(
            record["capture_id"] == index["capture_id"]
            and record["instructions"]
            == int(index["inference"]["instructions"]["value"]),
            "retirement mismatch",
        )
        e = read(events_path)
        parts = e["units"]
        total = e["total"]
        point_cycles = point_ret = 0
        for u, c in zip(read(path / "inputs/units.json"), parts, strict=True):
            (n,) = u["nodes"]
            require(
                c["instructions"] == u["instructions"],
                "unit independent retirements differ",
            )
            if n in nodes:
                point_cycles += c["cycles"]
                point_ret += c["instructions"]
            units.append(dict(configuration=variant, node=n, pointwise=n in nodes, **c))
        size = read(model / "rv64/build.json")["section_sizes"]
        cycles = record["cycles"]
        ret = record["instructions"]
        rows.append(
            dict(
                configuration=variant,
                state="PASS",
                cycles=cycles,
                instructions=ret,
                cpi=cycles / ret,
                speedup_vs_2x4=reference["cycles"] / cycles,
                saved_cycles_vs_2x4=reference["cycles"] - cycles,
                reduction_vs_2x4=1 - cycles / reference["cycles"],
                pointwise_cycles=point_cycles,
                pointwise_instructions=point_ret,
                other_cycles_including_wrapper=cycles - point_cycles,
                other_instructions_including_wrapper=ret - point_ret,
                **{
                    k: total[k]
                    for k in (
                        "i_fills",
                        "i_accesses",
                        "d_read_accesses",
                        "d_write_accesses",
                        "d_read_fills",
                        "d_write_fills",
                        "d_cache_wait",
                        "i_cache_wait",
                        "load_use",
                        "store_load_interlock",
                    )
                },
                elf_file_bytes=(model / "rv64/a0.elf").stat().st_size,
                text_bytes=size[".text"],
                rodata_bytes=size[".rodata"],
                bss_bytes=size[".bss"],
                output_sha256=output_hash,
                elf_sha256=index["elf_sha256"],
                simulator_sha256=record["simulator_sha256"],
                capture_id=record["capture_id"],
                evidence_dir=str(
                    path.relative_to(ROOT) if path.is_absolute() else path
                ),
            )
        )
    require(
        len(rows) == len({r["configuration"] for r in rows}),
        "include representative repeats separately",
    )
    require(
        {r["configuration"] for r in rows} == {"2x4", policy["best_global"], "mixed"},
        "full matrix incomplete",
    )
    table(OUT / "full_model_comparison.csv", rows)
    table(OUT / "full_model_operator_counters.csv", units)
    if (WORK / "mixed/verification.json").is_file():
        folder = WORK / "mixed"
        import shutil

        compact = OUT / "receipts/mixed/software"
        compact.mkdir(parents=True, exist_ok=True)
        for name in (
            "verification.json",
            "rv64/build.json",
            "native/differential.json",
            "capture/differential.json",
            "sanitized/differential.json",
            "full-summary/summary.json",
            "manifest.json",
        ):
            shutil.copyfile(folder / name, compact / name.replace("/", "-"))
    print(
        json.dumps(
            [
                {
                    k: r[k]
                    for k in (
                        "configuration",
                        "cycles",
                        "instructions",
                        "speedup_vs_2x4",
                    )
                }
                for r in rows
            ],
            indent=2,
        )
    )


if __name__ == "__main__":
    collect(sys.argv[1:])
