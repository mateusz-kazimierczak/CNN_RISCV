"""Build and run the one-factor D-cache matrix against the verified Stage 1 X5 control."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

from tools.cvw import run
from tools.cvw.prepare import WALLY_REVISION

from tools.cvw.post_x5.stage1 import (
    GEOMETRY, PIN, ROOT, START, check_events, read, require, timed_command,
    prepare_overlay, unit_boundaries,
)

STAGE1 = ROOT / "results/experiments/post-x5/stage-1"
WORKERS = 8
BUILD_WORKERS = 2
TIMEOUT = 14400
DCACHE = ("DCACHE_NUMWAYS", "DCACHE_WAYSIZEINBYTES", "DCACHE_LINELENINBITS")


@dataclass(frozen=True)
class Geometry:
    capacity_kib: int
    ways: int
    line_bytes: int

    def __post_init__(self):
        capacity = self.capacity_kib * 1024
        for value in (capacity, self.ways, self.line_bytes):
            require(value > 0 and value & (value - 1) == 0, "cache parameters must be powers of two")
        require(capacity % (self.ways * self.line_bytes) == 0 and self.sets >= 2,
                "Wally requires at least two complete sets")
        require(self.line_bytes * 8 // GEOMETRY["ahb_bits"] in (4, 8, 16),
                "unsupported Wally AHB burst length")
        require(self.tag_bits > 0, "cache geometry exhausts physical address bits")

    @property
    def sets(self):
        return self.capacity_kib * 1024 // (self.ways * self.line_bytes)

    @property
    def stride(self):
        return self.sets * self.line_bytes

    @property
    def tag_bits(self):
        return 56 - (self.stride.bit_length() - 1)

    @property
    def label(self):
        return f"d{self.capacity_kib}k-w{self.ways}-l{self.line_bytes}"

    @property
    def parameters(self):
        return dict(zip(DCACHE, (self.ways, self.stride, self.line_bytes * 8)))

    @property
    def elaborated(self):
        return GEOMETRY | dict(d_ways=self.ways, d_sets=self.sets, d_line_bytes=self.line_bytes)

    def describe(self):
        return asdict(self) | dict(
            capacity_bytes=self.capacity_kib * 1024, sets=self.sets, way_bytes=self.stride,
            physical_address_bits=56, tag_bits=self.tag_bits, index_bits=self.sets.bit_length() - 1,
            offset_bits=self.line_bytes.bit_length() - 1,
            ahb_beats_per_d_line=self.line_bytes * 8 // GEOMETRY["ahb_bits"],
            replacement="direct mapped" if self.ways == 1 else "tree pseudo-LRU",
            parameters=self.parameters, elaborated=self.elaborated,
        )


DEFAULT = Geometry(16, 4, 64)
B1_ALT = Geometry(4, 4, 64)
SWEEPS = {
    "capacity": [Geometry(kib, 4, 64) for kib in (4, 8, 16, 32, 64)],
    "associativity": [Geometry(16, ways, 64) for ways in (1, 2, 4, 8)],
    "line_size": [Geometry(16, 4, size) for size in (32, 64, 128)],
}
POINTS = [DEFAULT, *(g for g in dict.fromkeys(g for axis in SWEEPS.values() for g in axis) if g != DEFAULT)]


def rewrite_config(source, geometry):
    for name, target in geometry.parameters.items():
        pattern = rf"(\blocalparam\s+{name}\s*=\s*32'd)(\d+)(;)"
        matches = list(re.finditer(pattern, source))
        require(len(matches) == 1 and int(matches[0][2]) == DEFAULT.parameters[name],
                f"unexpected archived declaration for {name}")
        source = re.sub(pattern, lambda match: f"{match[1]}{target}{match[3]}", source)
    return source


def references():
    references = {}
    manifest = read(STAGE1 / "run_manifest.json")
    require(manifest["status"] == "PASS" and manifest["x5_repeat_exact"], "Stage 1 is unverified")
    for checkpoint, directory, basename in (
        ("X5", "full-x5", "x5_workloads.json"), ("B1", "baseline", "workloads.json"),
    ):
        accepted = manifest["accepted"][checkpoint]
        events = STAGE1 / accepted["events"]
        receipt = read(STAGE1 / accepted["receipt"])
        historical = read(ROOT / "results/cvw" / directory / "summary.json")["runs"][checkpoint]
        contract = ROOT / "tools/cvw" / basename
        require(accepted["status"] == receipt["status"] == "PASS" and
                run.digest(events) == accepted["events_sha256"] == receipt["events_sha256"],
                f"{checkpoint} Stage 1 receipt changed")
        payload = read(events)
        require(payload["geometry"] == GEOMETRY and
                all(payload["total"][k] == int(historical[k]) for k in ("cycles", "instructions")) and
                receipt["elf_sha256"] == historical["elf_sha256"] == read(contract)[checkpoint]["elf_sha256"] and
                receipt["contract_sha256"] == run.digest(contract),
                f"{checkpoint} Stage 1 controls differ")
        references[checkpoint] = (historical, contract, receipt, payload)
    return references


def build_overlay(checkpoint, geometry, paths, refs):
    label = f"{checkpoint}-{geometry.label}"
    overlay = paths / "overlays" / label
    historical, _, prior, _ = refs[checkpoint]
    prepare_overlay(checkpoint, overlay, historical["integration"])
    manifest = overlay / "integration.json"
    record = read(manifest)
    relconfig = f"config/{record['configuration']}/config.vh"
    config = overlay / relconfig
    require(record["config_sha256"] == prior["integration"]["config_sha256"] and
            record["monitor_sha256"] == prior["integration"]["monitor_sha256"] and
            record["testbench_sha256"] == prior["integration"]["testbench_sha256"] and
            record["files_sha256"] == prior["integration"]["files_sha256"],
            "Stage 1 overlay does not reproduce")
    baseline = config.read_text()
    candidate = rewrite_config(baseline, geometry)
    config.write_text(candidate)
    (paths / "configs" / f"{label}.vh").write_text(candidate)
    record["stage2_geometry"] = geometry.describe()
    record["stage2_geometry_id"] = label
    record["stage2_base_config_sha256"] = record["config_sha256"]
    record["config_sha256"] = run.digest(config)
    record["files_sha256"][relconfig] = record["config_sha256"]
    record["project_sources_sha256"][str(Path(__file__).relative_to(ROOT))] = run.digest(Path(__file__))
    run.write_json(manifest, record)
    return overlay


def fixture(checkpoint, geometry, overlay, path):
    base = (ROOT / "tools/cvw/smoke.S").read_text()
    # Fill every way in one set and force a dirty eviction. Reload the first
    # address, then store and reload aligned words on opposite sides of a line boundary.
    code = [
        "la t4, profile_lines", "mv t5, t4", "la t6, profile_next",
        "sub t6, t6, t4", "li t1, 93", "sd t1, 0(t4)",
    ]
    head_count = 8  # Each la contributes two instructions.
    for _ in range(geometry.ways):
        code += ["add t4, t4, t6", "sd t1, 0(t4)"]
    l = geometry.line_bytes
    code += [
        "ld t3, 0(t5)", "bne t3, t1, 6f", "la t4, profile_boundary",
        f"sd t1, {l - 8}(t4)", "li t1, 77", f"sd t1, {l}(t4)",
        f"ld t3, {l}(t4)", "bne t3, t1, 6f", "li t1, 93",
        f"ld t3, {l - 8}(t4)", "bne t3, t1, 6f",
    ]
    extra = head_count + geometry.ways * 2 + 12
    storage = (f"\n.balign {geometry.stride}\n.space {l * 2}\n"
               f"profile_lines: .space {geometry.stride}\nprofile_next: "
               f".space {geometry.stride * (geometry.ways - 1) + l}\n"
               f".balign {l}\nprofile_boundary: .space {l * 2}\n")
    source = path.with_suffix(".S")
    source.write_text(base.replace("smoke_invoke:\n", "smoke_invoke:\n  " + "\n  ".join(code) + "\n")
                      .replace('.section .tohost,"aw"', storage + '.section .tohost,"aw"'))
    command = [sys.executable, "tools/cvw/smoke.py", "--wally", str(overlay), "--output", str(path),
               "--jobs", "4", "--profile", "--fixture", str(source), "--extra-instructions", str(extra)]
    if checkpoint == "X5":
        command += ["--custom", "X4"]
    timed_command(command, path.with_suffix(".log"), 1200)
    events = read(path / "events.json")
    row = events["total"]
    check_events(row, directed=True)
    require(events["geometry"] == geometry.elaborated, "fixture elaborated geometry differs")
    require(row["d_write_fills"] >= geometry.ways + 3 and row["d_writebacks"] >= 1,
            "fixture did not exercise line allocation and dirty eviction")
    require(row["ahb_write_bytes"] == row["d_writebacks"] * l, "fixture writeback burst size differs")
    expected = bytes((index ^ 0x5a) & 255 for index in range(1000))
    require((path / "correct-output.bin").read_bytes() == expected, "fixture dirty projection differs")
    return {"status": "PASS", "events_sha256": run.digest(path / "events.json"),
            "verification_sha256": run.digest(path / "verification.json"),
            "source_sha256": run.digest(source)}


def verify_model(checkpoint, geometry, output, refs, units=None):
    historical, contract, old, prior_payload = refs[checkpoint]
    payload = read(output / "events.json")
    record = read(output / "run.json")
    work = read(contract)[checkpoint]
    require(record["status"] == "PASS" and record["configuration"] == checkpoint and
            record["elf_sha256"] == old["elf_sha256"] and record["contract_sha256"] == old["contract_sha256"] and
            record["workload"] == work and run.digest(output / "events.json") == record["events_sha256"],
            "model run identity or completion differs")
    require(record["output_bytes_compared"] == 1000 and
            run.digest(output / "output.bin") == record["output_sha256"] == old["output_sha256"] and
            record["metrics"].get("custom_instructions", {}) == work.get("custom_instructions", {}),
            "output or independent custom counts differ")
    require(record["simulator_sha256"] == record["expected_simulator_sha256"], "simulator changed")
    row = payload["total"]
    require(payload["geometry"] == geometry.elaborated and
            row["instructions"] == int(historical["instructions"]), "model geometry or retirements differ")
    check_events(row)
    for event in ("xqmac8", "xrequant", "xdwmac8"):
        require(row[event] == int(work.get("custom_instructions", {}).get(event, 0)),
                f"monitored arithmetic retirements differ for {event}")
    if geometry == DEFAULT:
        require(payload == prior_payload, "default point differs from the verified Stage 1 counters")
    if units:
        require(len(payload["units"]) == len(units) and
                all(item["instructions"] == info["spike_instructions"]
                    for item, info in zip(payload["units"], units)), "execution-unit retirements differ")
        require(all(sum(item[key] for item in payload["units"]) <= value for key, value in row.items()),
                "execution-unit counters overlap")
    return {"status": "PASS", "events_sha256": record["events_sha256"],
            "cycles": row["cycles"], "instructions": row["instructions"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("attempt", type=Path)
    parser.add_argument("--repeat", help="repeat a named X5 geometry from a completed sweep")
    parser.add_argument("--verified-attempt", type=Path, help="completed attempt used for the repeat")
    args = parser.parse_args()
    attempt = args.attempt.resolve()
    require(not (attempt / "run_manifest.json").exists(), "attempt already has a manifest")
    for name in ("overlays", "configs", "fixtures", "inputs", "runs"):
        (attempt / name).mkdir(parents=True)
    refs = references()
    planned = [("X5", g) for g in POINTS] + [("B1", B1_ALT)]
    if args.repeat:
        candidates = [g for g in POINTS if g.label == args.repeat]
        require(len(candidates) == 1 and args.verified_attempt, "repeat requires a listed prior geometry")
        prior = read(args.verified_attempt / "run_manifest.json")
        require(all(prior["runs"][f"X5-{g.label}"]["status"] == "PASS" for g in POINTS),
                "repeat requires a verified X5 sweep")
        planned = [("X5", candidates[0])]
    else:
        require(not args.verified_attempt, "--verified-attempt requires --repeat")

    def label(point):
        checkpoint, geometry = point
        return f"{checkpoint}-{geometry.label}"

    manifest_path = attempt / "run_manifest.json"
    manifest = dict(status="RUNNING", starting_commit=START, supervisor_pid=os.getpid(),
                    runs={label(p): {"status": "PLANNED"} for p in planned},
                    fixtures={label(p): {"status": "PLANNED"} for p in planned},
                    measured_stage1_x5_receipt_sha256=run.digest(STAGE1 / "receipts/X5/run.json"),
                    repeat_of=str(args.verified_attempt) if args.repeat else None)
    run.write_json(manifest_path, manifest)
    matrix = dict(default=DEFAULT.label, b1_comparison=B1_ALT.label,
                  sweeps={name: [g.label for g in axis] for name, axis in SWEEPS.items()},
                  configurations={g.label: g.describe() for g in POINTS})
    run.write_json(attempt / "cache_configurations.json", matrix)

    try:
        for dependency, revision in (("cvw", WALLY_REVISION),
                                     ("verilator-src", PIN)):
            tree = ROOT / ".deps" / dependency
            require(subprocess.check_output(["git", "-C", tree, "rev-parse", "HEAD"], text=True).strip() == revision
                    and not subprocess.check_output(["git", "-C", tree, "diff", "HEAD", "--"]),
                    f"{dependency} must be clean and pinned")
        manifest.update(verilator_binary_sha256=run.digest(ROOT / ".deps/verilator/bin/verilator_bin"),
                        verilator_revision=PIN, cwd=str(ROOT), cpus=os.cpu_count(),
                        meminfo=Path("/proc/meminfo").read_text().splitlines()[:3],
                        simulator_workers=WORKERS, concurrent_builds=BUILD_WORKERS)
        table = attempt / "x5-units.txt"
        x5_elf = ROOT / "build/cvw/x5-inputs/X5.elf"
        units = unit_boundaries(x5_elf, read(refs["X5"][1])["X5"], table)
        require(run.digest(table) == refs["X5"][2]["profile_units_sha256"], "X5 operator map differs from Stage 1")
        paths = {}

        def preflight(point):
            checkpoint, geometry = point
            key = label(point)
            overlay = build_overlay(checkpoint, geometry, attempt, refs)
            paths[key] = overlay
            return fixture(checkpoint, geometry, overlay, attempt / "fixtures" / key)

        def model(point):
            checkpoint, geometry = point
            key = label(point)
            overlay = paths[key]
            output = attempt / "runs" / key
            inputs = attempt / "inputs" / key
            inputs.mkdir()
            source = ROOT / "build/cvw" / ("x5-inputs" if checkpoint == "X5" else "inputs")
            for name in (f"{checkpoint}.elf", "expected-output.bin"):
                shutil.copyfile(source / name, inputs / name)
            config = read(overlay / "integration.json")["configuration"]
            simulator = overlay / "sim/verilator/wkdir" / f"{config}_testbench/Vtestbench"
            command = [sys.executable, "tools/cvw/run.py", checkpoint, "--output", str(output),
                       "--contract", str(refs[checkpoint][1]), "--inputs", str(inputs), "--wally", str(overlay),
                       "--jobs", "4", "--timeout", str(TIMEOUT), "--max-cycles", "3000000000",
                       "--expected-simulator-sha256", run.digest(simulator), "--profile-events"]
            if checkpoint == "X5":
                command += ["--profile-units", str(table)]
            timed_command(command, output.with_suffix(".log"), TIMEOUT + 100)
            result = verify_model(checkpoint, geometry, output, refs, units if checkpoint == "X5" else None)
            if args.repeat:
                older = args.verified_attempt / "runs" / key
                require(run.digest(older / "events.json") == prior["runs"][key]["events_sha256"] ==
                        result["events_sha256"], "repeat counter records differ")
            return result

        def capture(future, statuses, key):
            try:
                statuses[key] = future.result()
            except Exception as exc:
                statuses[key] = {"status": "FAIL", "error": str(exc)}
            run.write_json(manifest_path, manifest)

        control = planned[0]
        key = label(control)
        manifest["fixtures"][key]["status"] = "RUNNING"
        run.write_json(manifest_path, manifest)
        manifest["fixtures"][key] = preflight(control)
        with ThreadPoolExecutor(max_workers=WORKERS) as simulations, ThreadPoolExecutor(max_workers=BUILD_WORKERS) as builds:
            manifest["runs"][key]["status"] = "RUNNING"
            run.write_json(manifest_path, manifest)
            anchor = simulations.submit(model, control)
            remaining = planned[1:]
            for point in remaining:
                manifest["fixtures"][label(point)]["status"] = "RUNNING"
            run.write_json(manifest_path, manifest)
            preflights = {builds.submit(preflight, point): point for point in remaining}
            for future in as_completed(preflights):
                point = preflights[future]
                capture(future, manifest["fixtures"], label(point))
            capture(anchor, manifest["runs"], key)
            require(manifest["runs"][key]["status"] == "PASS", "default or repeat did not pass")
            eligible = [point for point in reversed(remaining)  # start the long B1 contrast first
                        if manifest["fixtures"][label(point)]["status"] == "PASS"]
            futures = {simulations.submit(model, point): label(point) for point in eligible}
            for name in futures.values():
                manifest["runs"][name]["status"] = "RUNNING"
            run.write_json(manifest_path, manifest)
            repeat_job = None
            for future in as_completed(futures):
                capture(future, manifest["runs"], futures[future])
                x5_runs = {g.label: manifest["runs"][f"X5-{g.label}"] for g in POINTS}
                if repeat_job is None and all(record["status"] == "PASS" for record in x5_runs.values()):
                    winner = min(x5_runs, key=lambda name: (x5_runs[name]["cycles"], name != DEFAULT.label, name))
                    repeat_path = attempt.with_name(attempt.name + "-repeat")
                    manifest["repeat"] = {"status": "RUNNING", "geometry": winner, "attempt": repeat_path.name}
                    run.write_json(manifest_path, manifest)
                    repeat_job = simulations.submit(timed_command, [
                        sys.executable, "-m", "tools.cvw.post_x5.stage2", str(repeat_path),
                        "--repeat", winner, "--verified-attempt", str(attempt),
                    ], attempt / "repeat.log", TIMEOUT + 1500)
            if repeat_job:
                repeat_job.result()
                repeat_receipt = read(repeat_path / "run_manifest.json")
                require(repeat_receipt["status"] == "PASS", "winner repeat did not pass")
                manifest["repeat"]["status"] = "PASS"
        manifest["status"] = "PASS" if all(p["status"] == "PASS" for p in manifest["runs"].values()) else "PARTIAL"
    except Exception as exc:
        manifest.update(status="PARTIAL", error=str(exc))
        raise
    finally:
        for statuses in (manifest["runs"], manifest["fixtures"]):
            for key, record in statuses.items():
                if record["status"] in ("PLANNED", "RUNNING"):
                    record.update(status="BLOCKED", reason=manifest.get("error", "geometry fixture failed"))
        run.write_json(manifest_path, manifest)


if __name__ == "__main__":
    main()
