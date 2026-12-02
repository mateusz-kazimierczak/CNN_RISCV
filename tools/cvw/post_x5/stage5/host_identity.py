"""Hash the actual resolved RTL in each Stage 2 capacity overlay against the Stage 4 reference."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def index(values):
    return hashlib.sha256(
        json.dumps(values, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def cmd(*args):
    return subprocess.check_output(args, text=True).strip()


def hardware(overlay):
    meta = json.loads((overlay / "integration.json").read_text())
    config = "config/" + meta["configuration"] + "/config.vh"
    files = {config: sha(overlay / config)}
    for name in ("src", "config/shared"):
        for current, _, names in os.walk(overlay / name, followlinks=True):
            for filename in names:
                path = Path(current) / filename
                if path.suffix in (".sv", ".svh", ".v", ".vh"):
                    files[str(path.relative_to(overlay))] = sha(path)
    return files, config


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("project", type=Path)
    p.add_argument("stage4_overlay", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    project = args.project
    reference, active = hardware(args.stage4_overlay)
    all_geo = {}
    for capacity in (4, 8, 16, 32, 64):
        overlay = project / "overlays" / str(capacity)
        files, config = hardware(overlay)
        if files.keys() != reference.keys() or config != active:
            raise ValueError("RTL inventory differs")
        changed = [k for k, v in files.items() if v != reference[k]]
        if changed != ([] if capacity == 16 else [active]):
            raise ValueError("unexpected RTL/config changes: " + str(changed))
        all_geo[capacity] = dict(
            resolved_rtl_config_sha256=index(files),
            config_sha256=files[active],
            changes_vs_stage4=changed,
            hash_bound_files=len(files),
        )
    deps = project / "hardware/.deps"
    pins = {
        "cvw": "712ee9719467e9e9987cebd55926ae8e01b08770",
        "verilator-src": "24b2ac24c721fdad89bba75a492e02c6aa63f32e",
    }
    for repo, commit in pins.items():
        if cmd("git", "-C", str(deps / repo), "rev-parse", "HEAD") != commit or cmd(
            "git", "-C", str(deps / repo), "diff", "HEAD", "--"
        ):
            raise ValueError("unpinned or dirty source: " + repo)
    result = dict(
        status="PASS",
        system=platform.platform(),
        machine=platform.machine(),
        processor_count=os.cpu_count(),
        python=platform.python_version(),
        software_compiler="Frozen Stage 4 RV64 ELF; individual full compiler records in software_identities.json",
        fixture_assembler=cmd("riscv64-unknown-elf-as", "--version").splitlines()[0],
        fixture_linker=cmd("riscv64-unknown-elf-ld", "--version").splitlines()[0],
        verilator=cmd(str(deps / "verilator/bin/verilator"), "--version"),
        source_revisions=pins,
        verilator_binary_sha256=sha(deps / "verilator/bin/verilator_bin"),
        simulator_workers=2,
        concurrent_builds=1,
        jobs_per_build=4,
        stage2_source_sha256=sha(project / "hardware/tools/cvw/post_x5/stage2.py"),
        runner_source_sha256=sha(project / "hardware/tools/cvw/run.py"),
        worker_sha256=sha(project / "worker.py"),
        source_filter="All .sv .v .svh .vh under resolved src, config/shared, plus active config.vh. Testbench/monitors excluded; their hashes are in each run receipt. Synthesis top wrapper and CAD constraints are separate Stage 8 joins.",
        active_config=active,
        geometries=all_geo,
        stage4_resolved_rtl_config=reference,
    )
    with args.output.open("x") as out:
        json.dump(result, out, sort_keys=True, indent=2)
        out.write("\n")


if __name__ == "__main__":
    main()
