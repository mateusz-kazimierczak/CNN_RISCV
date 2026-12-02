"""Run the isolated Stage 1 CV-Wally matrix and preserve verified receipts."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

from tools.cvw import prepare, prepare_full_custom, run

ROOT = run.ROOT
PACKAGE = Path(__file__).resolve().parent
PIN = "24b2ac24c721fdad89bba75a492e02c6aa63f32e"
START = "0d947879305e94d10a9d38e1b6269173d3202de6"
CHECKPOINTS = {
    "X5": ("x5", "x5-inputs", "full-x5"),
    "B1": ("", "inputs", "baseline"),
    "X1": ("custom", "custom-inputs", "full-custom"),
    "X2": ("custom", "custom-inputs", "full-custom"),
    "X3": ("postinc", "postinc-inputs", "full-postinc"),
    "X4": ("dwmac", "dwmac-inputs", "full-dwmac"),
}
GEOMETRY = dict(i_ways=4, i_sets=64, i_line_bytes=64, d_ways=4, d_sets=64,
                d_line_bytes=64, ahb_bits=64, ram_bytes=2**27,
                ram_base=0x80000000, ram_latency=0, bpred=1)
PARTITION = (
    "retire_busy", "no_retire_lsu_only", "no_retire_ifu_only", "no_retire_ifu_lsu",
    "no_retire_other_global", "no_retire_decode_wait", "no_retire_flush",
    "no_retire_residual",
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_text())


def check_events(row, *, directed=False, whole_invocation=True):
    require(all(type(count) is int and 0 <= count < 2**64 for count in row.values()),
            "invalid event count")
    require(sum(row[key] for key in PARTITION) == row["cycles"], "cycle partition does not conserve")
    require(row["retire_busy"] == row["instructions"], "commit cycles disagree with retirements")
    if whole_invocation:
        require(row["d_line_bus_completions"] == sum(row[key] for key in (
            "d_read_fills", "d_write_fills", "d_unclassified_fills", "d_writebacks")),
            "D-cache data-phase acknowledgements do not reconcile with fills and writebacks")
    if directed:
        require(row["i_line_bus_completions"] == row["i_fills"], "I-cache bus and installed lines differ")
    require(row["branch_mispredicts"] <= min(row["branches"], row["control_mispredicts"]),
            "conditional mispredict count is inconsistent")
    require(row["ifu_lsu_overlap"] <= min(row["ifu_wait"], row["lsu_wait"]),
            "wait overlap exceeds its sources")


def prepare_overlay(checkpoint, overlay, historical):
    require(not overlay.exists(), f"overlay already exists: {overlay}")
    hardware = "X4" if checkpoint == "X5" else checkpoint
    if hardware == "B1":
        prepare.prepare(ROOT / ".deps/cvw", overlay)
    else:
        prepare_full_custom.prepare(hardware, overlay)
    path = overlay / "integration.json"
    record = read(path)
    for key in ("wally_revision", "configuration", "config_sha256", "testbench_sha256"):
        require(record[key] == historical[key], f"{checkpoint} differs from historical {key}")
    monitor_name = "testbench/project_monitor.svh"
    current_files = {name: sha for name, sha in record.get("files_sha256", {}).items()
                     if name != monitor_name}
    old_files = {name: sha for name, sha in historical.get("files_sha256", {}).items()
                 if name != monitor_name}
    require(current_files == old_files, f"{checkpoint} modified overlay-owned hardware or config")
    record["historical_monitor_sha256"] = historical["monitor_sha256"]
    monitor = overlay / "testbench/project_monitor.svh"
    record["unprofiled_monitor_sha256"] = record["monitor_sha256"]
    monitor.write_bytes(monitor.read_bytes() + b'\n`include "post_x5_events.svh"\n')
    include = "testbench/post_x5_events.svh"
    shutil.copyfile(PACKAGE / "events.svh", overlay / include)
    record["monitor_sha256"] = run.digest(monitor)
    record.setdefault("files_sha256", {}).update({
        "testbench/project_monitor.svh": record["monitor_sha256"],
        include: run.digest(overlay / include),
    })
    record.setdefault("project_sources_sha256", {}).update({
        str(path.relative_to(ROOT)): run.digest(path)
        for path in (PACKAGE / "events.svh", Path(__file__), ROOT / "tools/cvw/run.py",
                     ROOT / "tools/cvw/smoke.py", ROOT / "tools/cvw/prepare.py",
                     ROOT / "tools/cvw/windows_suite.sh")
    })
    record["profile_schema"] = 1
    run.write_json(path, record)
    return overlay


def unit_boundaries(elf, workload, output):
    summary = read(ROOT / "results/profiling/X5/summary.json")
    require(run.digest(elf) == workload["elf_sha256"] == summary["elf_sha256"],
            "operator evidence does not belong to the exact X5 ELF")
    require(summary["capture_id"] == workload["capture_id"], "operator source capture differs")
    instructions = subprocess.check_output(
        ["riscv64-unknown-elf-objdump", "-d", "--disassemble=a0_invoke", elf], text=True,
    )
    header = re.search(r"^([0-9a-f]+) <a0_invoke>:", instructions, re.M)
    require(header and int(header[1], 16) == int(workload["entry"], 16), "X5 invocation PC differs")
    calls = re.findall(r"^\s*([0-9a-f]+):\s+([0-9a-f]{8})\s+jal\s+(?:ra,\s*)?([0-9a-f]+) <(a0_node_\d+)>",
                       instructions, re.M)
    units = summary["units"]
    require([call[-1] for call in calls] == [unit["symbol"] for unit in units],
            "linked top-level calls differ from independently profiled execution units")
    rows = []
    for (pc, encoding, target, symbol), unit in zip(calls, units):
        integer = int(encoding, 16)
        offset = ((integer >> 31) << 20 | ((integer >> 21) & 0x3ff) << 1 |
                  ((integer >> 20) & 1) << 11 | integer & 0xff000)
        offset = (offset ^ (1 << 20)) - (1 << 20)
        call = int(pc, 16)
        entry = int(target, 16)
        require(integer & 0xfff == 0xef and call + offset == entry and
                run.loaded_bytes(elf, call, 4) == integer.to_bytes(4, "little"),
                f"linked JAL validation failed for {symbol}")
        rows.append(dict(unit_id=unit["id"], symbol=symbol, nodes=unit["nodes"],
                         implementation=unit["implementation"], call_pc=pc,
                         entry=target, return_pc=f"{call+4:x}", encoding=encoding,
                         spike_instructions=int(unit["metrics"]["instructions"]["value"])))
    output.write_text(f"{len(rows)}\n" + "".join(f"{row['entry']} {row['return_pc']}\n" for row in rows))
    run.write_json(output.with_suffix(".json"), dict(elf_sha256=summary["elf_sha256"],
                   capture_id=summary["capture_id"], units=rows))
    (output.parent / "x5-invoke.disasm").write_text(instructions)
    return rows


def timed_command(command, log, seconds):
    print(command, flush=True)
    with log.open("w") as stream:
        subprocess.run(command, cwd=ROOT, stdout=stream, stderr=subprocess.STDOUT,
                       timeout=seconds, check=True)


def verify_smoke(overlay, checkpoint, attempt, unprofiled=False, replay=None):
    name = "smoke-unprofiled" if unprofiled else "smoke"
    output = attempt / name / checkpoint
    output.parent.mkdir(parents=True, exist_ok=True)
    command = [sys.executable, "tools/cvw/smoke.py", "--wally", str(overlay),
               "--output", str(output), "--jobs", "4"]
    if not unprofiled:
        command.append("--profile")
    if replay:
        command += ["--replay-elf", str(replay)]
    hardware = "X4" if checkpoint == "X5" else checkpoint
    if hardware.startswith("X"):
        command += ["--custom", hardware]
    timed_command(command, output.with_suffix(".log"), 1200)
    receipt = read(output / "verification.json")
    if not unprofiled:
        events = read(output / "events.json")
        row = events["total"]
        check_events(row, directed=True)
        require(events["geometry"] == GEOMETRY and not events["units"], "unexpected smoke geometry or units")
        gate = receipt["cases"]["correct"]
        require(int(gate["metrics"]["instructions"]) == row["instructions"] and
                int(gate["metrics"]["cycles"]) == row["cycles"], "smoke window disagreement")
        for opcode, expected in gate.get("custom_instructions", {}).items():
            if opcode in row:
                require(row[opcode] == int(expected), f"smoke opcode mismatch for {opcode}")
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("attempt", type=Path, help="fresh directory created by windows_suite.sh")
    parser.add_argument("--retry", type=Path,
                        help="JSON file specifying a previous reference attempt and comparison checkpoints")
    opts = parser.parse_args()
    attempt = opts.attempt.resolve()
    attempt.mkdir(exist_ok=True)
    manifest_path = attempt / "run_manifest.json"
    require(not manifest_path.exists(), "attempt already has a manifest")
    retry = read(opts.retry) if opts.retry else None
    comparisons = tuple(retry["checkpoints"]) if retry else tuple(CHECKPOINTS)[1:]
    require(comparisons and len(comparisons) == len(set(comparisons)) and
            set(comparisons) <= set(CHECKPOINTS) - {"X5"}, "invalid comparison retry selection")
    names = comparisons if retry else ("X5", "X5-repeat", *comparisons)
    manifest = dict(status="RUNNING", starting_commit=START, supervisor_pid=os.getpid(),
                    runs={name: {"status": "PLANNED"} for name in names},
                    directed_tests={"status": "PLANNED"})
    run.write_json(manifest_path, manifest)
    try:
        manifest["verilator_revision"] = subprocess.check_output(
            ["git", "-C", ROOT / ".deps/verilator-src", "rev-parse", "HEAD"], text=True).strip()
        require(manifest["verilator_revision"] == PIN, "Verilator source revision is not pinned")
        for directory in ("cvw", "verilator-src"):
            require(not subprocess.check_output(
                ["git", "-C", ROOT / ".deps" / directory, "diff", "HEAD", "--"]),
                f"pinned dependency modified: {directory}")
        manifest["verilator_binary_sha256"] = run.digest(ROOT / ".deps/verilator/bin/verilator_bin")
        manifest["environment"] = dict(uname=list(os.uname()), cpus=os.cpu_count(),
                                       meminfo=Path("/proc/meminfo").read_text().splitlines()[:3])
        manifest["jobs"] = 4
        for name in ("overlays", "inputs", "runs"):
            (attempt / name).mkdir()
        references = {}
        for name, (prefix, inputs, historical) in CHECKPOINTS.items():
            contract = ROOT / "tools/cvw" / (f"{prefix}_workloads.json" if prefix else "workloads.json")
            original = read(ROOT / f"results/cvw/{historical}/summary.json")["runs"][name]
            references[name] = (contract, ROOT / "build/cvw" / inputs, original)
        manifest["directed_tests"]["status"] = "RUNNING"
        run.write_json(manifest_path, manifest)

        overlays = {}
        if not retry:
            contract, inputs, historical = references["X5"]
            table = attempt / "x5-units.txt"
            units = unit_boundaries(inputs / "X5.elf", read(contract)["X5"], table)
            manifest["operator_map_sha256"] = run.digest(table)
            overlays["X5"] = prepare_overlay("X5", attempt / "overlays/X5", historical["integration"])
            off = verify_smoke(overlays["X5"], "X5", attempt, unprofiled=True)
            on = verify_smoke(overlays["X5"], "X5", attempt,
                              replay=attempt / "smoke-unprofiled/X5/smoke.elf")
            require(off == on, "active profiling changed the X4 smoke fixture receipt")
            require((attempt / "smoke/X5/correct-output.bin").read_bytes() ==
                    (attempt / "smoke-unprofiled/X5/correct-output.bin").read_bytes(),
                    "active profiling changed fixture output")
            directed_counters(overlays["X5"], attempt)
            manifest["directed_tests"] = {"status": "PASS", "profile_disabled_equals_enabled": True}
        run.write_json(manifest_path, manifest)

        def model(label):
            name = label.removesuffix("-repeat")
            contract, source_inputs, historical = references[name]
            output = attempt / "runs" / label
            try:
                # wsim writes memfiles and symbol lists beside the ELF, so each run
                # owns a private copy, even when both repeats use the same binary.
                inputs = attempt / "inputs" / label
                inputs.mkdir()
                for file in (f"{name}.elf", "expected-output.bin"):
                    shutil.copyfile(source_inputs / file, inputs / file)
                overlay = overlays[name]
                config = read(overlay / "integration.json")["configuration"]
                simulator = overlay / "sim/verilator/wkdir" / f"{config}_testbench/Vtestbench"
                command = [sys.executable, "tools/cvw/run.py", name, "--output", str(output),
                           "--contract", str(contract), "--inputs", str(inputs), "--wally",
                           str(overlay), "--jobs", "4", "--timeout", "14400",
                           "--expected-simulator-sha256", run.digest(simulator), "--profile-events"]
                if name == "X5":
                    command += ["--profile-units", str(table)]
                timed_command(command, output.with_suffix(".log"), 14500)
                record = read(output / "run.json")
                events = read(output / "events.json")
                require(record["status"] == "PASS" and events["geometry"] == GEOMETRY,
                        "model verification or elaborated geometry failed")
                metrics = historical.get("metrics", historical)
                for key in ("cycles", "instructions"):
                    require(events["total"][key] == int(metrics[key]), f"{label} changed historical {key}")
                expected_output = historical.get("output_sha256", read(contract)["expected_output_sha256"])
                require(record["output_sha256"] == expected_output, "historical output differs")
                for key in ("xqmac8", "xrequant", "xdwmac8"):
                    expected = record["metrics"].get("custom_instructions", {}).get(key, "0")
                    require(events["total"][key] == int(expected), f"{key} differs from Spike")
                check_events(events["total"])
                if name == "X5":
                    require(len(events["units"]) == len(units), "wrong number of operator records")
                    for row, unit in zip(events["units"], units):
                        require(row["instructions"] == unit["spike_instructions"],
                                f"{unit['symbol']} does not reproduce independent Spike retirements")
                    for key, value in events["total"].items():
                        require(sum(row[key] for row in events["units"]) <= value, f"overlapping operator {key}")
                return dict(status="PASS", receipt=f"runs/{label}/run.json",
                            events=f"runs/{label}/events.json", events_sha256=record["events_sha256"])
            except Exception as error:
                return dict(status="FAIL", error=str(error), log=f"runs/{label}.log")

        def start_models(executor, batch):
            for name in batch:
                manifest["runs"][name]["status"] = "RUNNING"
            run.write_json(manifest_path, manifest)
            return {name: executor.submit(model, name) for name in batch}

        def finish_models(futures):
            labels = {future: name for name, future in futures.items()}
            for future in as_completed(labels):
                manifest["runs"][labels[future]] = future.result()
                run.write_json(manifest_path, manifest)

        with ThreadPoolExecutor(max_workers=3) as executor:
            x5 = start_models(executor, ("X5", "X5-repeat")) if not retry else None
            pending = []
            # Compiling and checking the other overlays uses only tiny fixtures.
            # Full-model jobs wait for both X5 references to pass.
            for name in comparisons:
                try:
                    overlays[name] = prepare_overlay(name, attempt / "overlays" / name,
                                                     references[name][2]["integration"])
                    verify_smoke(overlays[name], name, attempt)
                    pending.append(name)
                except Exception as error:
                    manifest["runs"][name] = dict(status="FAIL", error=str(error))
                run.write_json(manifest_path, manifest)
            if x5:
                finish_models(x5)
                require(all(manifest["runs"][name]["status"] == "PASS" for name in x5), "X5 reference failed")
                require((attempt / "runs/X5/events.json").read_bytes() ==
                        (attempt / "runs/X5-repeat/events.json").read_bytes(), "X5 counters differ on repeat")
            else:
                reference = Path(retry["reference_attempt"]).resolve()
                manifest["reference_attempt"] = str(reference)
                run.write_json(manifest_path, manifest)
                verify_reference_attempt(reference)
                manifest["directed_tests"] = {"status": "PASS", "reused_x5_directed_tests": True}
            manifest["x5_repeat_exact"] = True
            for start in range(0, len(pending), 3):
                finish_models(start_models(executor, pending[start:start+3]))
        manifest["status"] = "PASS" if all(item["status"] == "PASS" for item in manifest["runs"].values()) else "PARTIAL"
    except Exception as error:
        if manifest["directed_tests"]["status"] == "RUNNING":
            manifest["directed_tests"] = {"status": "FAIL", "error": str(error)}
        manifest.update(status="PARTIAL", error=str(error))
        raise
    finally:
        for record in manifest["runs"].values():
            if record["status"] == "PLANNED" and manifest.get("error"):
                record.update(status="BLOCKED", reason=manifest["error"])
        run.write_json(manifest_path, manifest)


def verify_reference_attempt(reference):
    deadline = time.monotonic() + 14500
    while time.monotonic() < deadline:
        prior = read(reference / "run_manifest.json")
        x5_runs = [prior["runs"][label] for label in ("X5", "X5-repeat")]
        require(prior["status"] == "RUNNING" or prior.get("x5_repeat_exact"),
                "reference attempt ended without a passing X5 repeat")
        if prior.get("x5_repeat_exact") and all(row["status"] == "PASS" for row in x5_runs):
            hashes = [run.digest(reference / row["events"]) for row in x5_runs]
            require(hashes[0] == hashes[1] == x5_runs[0]["events_sha256"] ==
                    x5_runs[1]["events_sha256"], "reference counter records changed")
            old_monitor = read(reference / x5_runs[0]["receipt"])["integration"]
            require(old_monitor["files_sha256"]["testbench/post_x5_events.svh"] ==
                    run.digest(PACKAGE / "events.svh"), "retry counter definitions differ from X5")
            return
        time.sleep(15)
    raise TimeoutError("timed out waiting for verified X5 reference simulations")


def directed_counters(overlay, attempt):
    base = (ROOT / "tools/cvw/smoke.S").read_text()
    fixtures = {
        # Same control flow and layout, with and without the third cold line.
        "cache-cold": ("ld t3, 128(t4)", "add t6, t3, zero"),
        "cache-warm": ("ld t3, 0(t4)", "add t6, t3, zero"),
        "cache-independent": ("ld t3, 128(t4)", "add t6, zero, zero"),
    }
    extra = """
  .option push
  .option norvc
  la t4, profile_lines
  ld t3, 0(t4)
  ld t3, 64(t4)
  sd zero, 0(t4)
  {load}
  {consumer}
  .option pop
"""
    storage = "\n.balign 4096\n.space 512\nprofile_lines: .zero 192\n"
    rows = {}
    for label, (load, consumer) in fixtures.items():
        output = attempt / "directed" / label
        output.parent.mkdir(exist_ok=True)
        fixture = output.with_suffix(".S")
        text = base.replace("smoke_invoke:\n", "smoke_invoke:\n" + extra.format(load=load, consumer=consumer))
        fixture.write_text(text.replace('.section .tohost,"aw"', storage + '.section .tohost,"aw"'))
        timed_command([sys.executable, "tools/cvw/smoke.py", "--wally", str(overlay),
                       "--output", str(output), "--custom", "X4", "--profile", "--fixture",
                       str(fixture), "--extra-instructions", "7", "--jobs", "4"],
                      output.with_suffix(".log"), 1200)
        rows[label] = read(output / "events.json")["total"]
        check_events(rows[label], directed=True)
    cold, warm, independent = (rows[key] for key in fixtures)
    for key in ("instructions", "branches", "d_read_accesses", "d_write_accesses",
                "xqmac8", "xrequant", "xdwmac8"):
        require(cold[key] == warm[key] == independent[key], f"directed counts differ for {key}")
    require(cold["d_read_fills"] == warm["d_read_fills"] + 1, "one new line did not produce one fill")
    require(cold["d_cache_wait"] > warm["d_cache_wait"] + 1, "cold line did not stall for multiple cycles")
    require(cold["load_use"] == independent["load_use"] + 1, "load-use fixture did not produce one bubble")
    require(cold["d_read_fills"] == independent["d_read_fills"], "dependency changed cold line count")
    require(cold["branches"] == 13, "hand-counted conditional branches differ")

    output = attempt / "directed/dirty-eviction"
    fixture = output.with_suffix(".S")
    stores = "  la t4, profile_lines\n  li t6, 4096\n  sd zero, 0(t4)\n"
    stores += "  add t4, t4, t6\n  sd zero, 0(t4)\n" * 4
    storage = "\n.balign 4096\n.space 1024\nprofile_lines: .zero 16448\n"
    fixture.write_text(base.replace("smoke_invoke:\n", "smoke_invoke:\n" + stores)
                       .replace('.section .tohost,"aw"', storage + '.section .tohost,"aw"'))
    timed_command([sys.executable, "tools/cvw/smoke.py", "--wally", str(overlay),
                   "--output", str(output), "--custom", "X4", "--profile", "--fixture",
                   str(fixture), "--extra-instructions", "12", "--jobs", "4"],
                  output.with_suffix(".log"), 1200)
    eviction = read(output / "events.json")["total"]
    check_events(eviction, directed=True)
    reference = read(attempt / "smoke/X5/events.json")["total"]
    for key, delta in (("d_write_accesses", 5), ("d_write_fills", 5),
                       ("d_writebacks", 1), ("ahb_write_beats", 8), ("ahb_write_bytes", 64)):
        require(eviction[key] - reference[key] == delta, f"dirty-line fixture differs for {key}")
    rows["dirty-eviction"] = eviction
    run.write_json(attempt / "directed/verification.json", rows)


if __name__ == "__main__":
    main()
