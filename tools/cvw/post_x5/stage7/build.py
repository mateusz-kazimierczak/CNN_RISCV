"""Build hardware in a new stage-private WSL project, from verified retained overlays."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
S1 = Path("/home/mat/code/arch_project-post-x5-s1-20261202-a05")
S2 = Path("/home/mat/code/arch_project-post-x5-s2-20261202-a01")
S4 = Path("/home/mat/code/arch_project-post-x5-s4-full-20261202")
A1 = S1 / "build/experiments/post-x5/stage-1/stage1-20261202-a05"
A2 = S2 / "build/experiments/post-x5/stage-2/stage2-20261202-a01"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def save(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
    tmp.replace(path)


def require(value, reason):
    if not value:
        raise ValueError(reason)


def build(project, core, capacity, delay):
    name = f"{core}-k{capacity}-l{delay}"
    root = project / "builds" / name
    root.mkdir(parents=True, exist_ok=False)
    geom = f"X5-d{capacity}k-w4-l64"
    baseline = A1 / "overlays" / core if capacity == 16 else A2 / "overlays" / geom
    receipt = read(
        (A1 / "runs" / core if capacity == 16 else A2 / "runs" / geom) / "run.json"
    )
    require(
        receipt["status"] == "PASS"
        and read(baseline / "integration.json") == receipt["integration"],
        "retained baseline identity",
    )
    overlay = root / "overlay"
    shutil.copytree(
        baseline,
        overlay,
        symlinks=True,
        ignore=shutil.ignore_patterns("wkdir", "logs", "testlists"),
    )
    record = read(overlay / "integration.json")
    config_rel = f"config/{record['configuration']}/config.vh"
    config = overlay / config_rel
    for rel, sha in (
        record["files_sha256"]
        | {
            config_rel: record["config_sha256"],
            "testbench/testbench.sv": record["testbench_sha256"],
        }
    ).items():
        require(digest(overlay / rel) == sha, f"retained baseline source {rel}")
    text = config.read_text()
    original = "localparam RAM_LATENCY = 32'b0;"
    require(
        text.count(original) == 1 and not config.is_symlink(), "latency declaration"
    )
    if delay:
        config.write_text(
            text.replace(original, f"localparam RAM_LATENCY = 32'd{delay};")
        )
    monitor = overlay / "testbench/project_monitor.svh"
    require(not monitor.is_symlink(), "private monitor")
    with monitor.open("a") as out:
        out.write('\n`include "stage7_ram_bus.svh"\n')
    shutil.copyfile(HERE / "ram_bus.svh", overlay / "testbench/stage7_ram_bus.svh")
    record["stage7_baseline_integration_sha256"] = digest(baseline / "integration.json")
    record["stage7_configured_ram_latency"] = delay
    record["monitor_sha256"] = digest(monitor)
    record["config_sha256"] = digest(config)
    record["files_sha256"].update(
        {
            rel: digest(overlay / rel)
            for rel in [
                config_rel,
                "testbench/project_monitor.svh",
                "testbench/stage7_ram_bus.svh",
                "src/uncore/ram_ahb.sv",
            ]
        }
    )
    save(overlay / "integration.json", record)
    env = dict(os.environ, WALLY=str(overlay), RISCV=str(project / ".deps"), JOBS="4")
    env["PATH"] = str(project / ".deps/verilator/bin") + ":" + env["PATH"]
    command = [
        "make",
        "-C",
        str(overlay / "sim/verilator"),
        f"WALLYCONF={record['configuration']}",
        "TESTBENCH=testbench",
        "PARAM_ARGS=",
        "DEFINE_ARGS=",
        "BUILD_HASH=",
        "JOBS=4",
    ]
    with (root / "build.log").open("w") as log:
        subprocess.run(
            command, env=env, stdout=log, stderr=subprocess.STDOUT, check=True
        )
    binary = (
        overlay
        / "sim/verilator/wkdir"
        / (record["configuration"] + "_testbench")
        / "Vtestbench"
    )
    save(
        root / "build.json",
        dict(
            status="PASS",
            command=command,
            core=core,
            capacity_kib=capacity,
            delay=delay,
            simulator_sha256=digest(binary),
            integration_sha256=digest(overlay / "integration.json"),
            baseline_receipt_sha256=digest(
                (A1 / "runs" / core if capacity == 16 else A2 / "runs" / geom)
                / "run.json"
            ),
            verilator=subprocess.check_output(
                [project / ".deps/verilator/bin/verilator", "--version"], text=True
            ).strip(),
        ),
    )
    print(name, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("project", type=Path)
    p.add_argument(
        "--x5-capacity",
        type=int,
        choices=(8, 16, 32, 64),
        help="Build only this X5 geometry for an integration bridge",
    )
    args = p.parse_args()
    geometries = (
        [("X5", args.x5_capacity)]
        if args.x5_capacity
        else [("X5", 16), ("X5", 64), ("B1", 16)]
    )
    for core, capacity in geometries:
        for delay in (0, 10, 20, 5):
            build(args.project, core, capacity, delay)
