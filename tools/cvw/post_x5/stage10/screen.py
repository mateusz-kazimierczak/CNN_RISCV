"""Generate and screen opt-in residual policies against the Stage 6 control."""

import argparse
import json
import shutil
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

from tools.cvw.post_x5.stage4 import replay, software
from tools.cvw.post_x5.stage4_validation.export_full import export
from tools.hardware_experiments import flags, stages

WORK = ROOT / "build/experiments/post-x5/stage-10"
EVIDENCE = ROOT / "results/experiments/post-x5"
FROZEN = EVIDENCE / "stage-6"
REFERENCE = ROOT.parent / "arch_project-stage6/build/experiments/post-x5/stage-6"
DEPTHWISE = (2, 5, 8, 12, 15, 19, 22, 26, 30, 33, 37, 41, 44, 48, 52, 56)
SCREEN = (2, 5, 15, 37, 33, 12, 1, 61)
POLICIES = {
    "control": {},
    "ordered": {**dict.fromkeys(DEPTHWISE, "D1"), 1: "stem-loads", 61: "packed-fc"},
    "paired": {**dict.fromkeys(DEPTHWISE, "D2"), 1: "stem-pair", 61: "packed-fc"},
    "store32": dict.fromkeys(DEPTHWISE, "D3w"),
    "store64": dict.fromkeys(DEPTHWISE, "D3d"),
    "spatial4": dict.fromkeys(DEPTHWISE, "D4"),
    "combined": dict.fromkeys(DEPTHWISE, "D5"),
}


def run(*args):
    subprocess.run([sys.executable, *map(str, args)], cwd=ROOT, check=True)


def generate(label, residual):
    work = WORK / label
    settings = WORK / (label + ".json")
    settings.parent.mkdir(parents=True, exist_ok=True)
    settings.write_text(json.dumps(residual, indent=2) + "\n")
    opts = flags(stages()[-1])
    tiling = replay.read(EVIDENCE / "stage-4/tile_selection.json")["overrides"]
    schedules = replay.read(FROZEN / "software/layer/manifest.json")["pointwise_schedules"]
    for node, tile in tiling.items():
        if tile != "2x4":
            opts.extend(["--pointwise-tile", f"{node}:{tile.replace('x', ':')}"])
    for node, schedule in schedules.items():
        opts.extend(["--pointwise-schedule", f"{node}:{schedule}"])
    run("-m", "compiler", "generate", "models/efficientnet-lite0-int8.tflite",
        "--config", "X5", "--output-dir", work, "--residual-policy", settings, *opts)
    run("tools/build_a0.py", "build", "--generated-dir", work, "--kind", "rv64")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("generate", "correctness", "prepare", "measure",
                                            "profile", "export", "full"))
    parser.add_argument("label")
    parser.add_argument("--policy", type=Path)
    parser.add_argument("--all-depthwise", action="store_true")
    parser.add_argument("--attempt", default="rtl-a01")
    args = parser.parse_args()
    replay.WORK = software.WORK = WORK
    if args.label in (".", "..") or Path(args.label).name != args.label:
        parser.error("label must name one private experiment")
    directory = WORK / args.label
    replay_dir = WORK / "replay" / ("D0" if args.label == "control" else args.label)
    if args.all_depthwise:
        replay_dir = replay_dir.with_name(replay_dir.name + "-all")
    if args.action == "generate":
        residual = replay.read(args.policy) if args.policy else POLICIES[args.label]
        generate(args.label, residual)
    elif args.action == "correctness":
        for kind in ("native", "capture", "sanitized"):
            for action in ("build", "compare"):
                run("tools/build_a0.py", action, "--kind", kind,
                    "--generated-dir", directory)
    elif args.action == "prepare":
        nodes = (*[n for n in DEPTHWISE if n != 8], 1) if args.all_depthwise else SCREEN
        label = "D0" if args.label == "control" else args.label
        replay.prepare(label, replay_dir, nodes)
    elif args.action == "measure":
        replay.measure(replay_dir, args.attempt)
    elif args.action == "profile":
        verified = software.verify_correctness(directory)
        run("tools/xqmac8/full_input.py", "--generated-dir", directory)
        run("tools/profile_compiler.py", "run", "--build-manifest", directory / "rv64/build.json",
            "--checkpoint", "Stage10-" + args.label, "--output-root", directory / "full-profiles",
            "--results-dir", directory / "full-summary")
        replay.write(directory / "verification.json", {
            "verification": verified, "elf_sha256": replay.digest(directory / "rv64/a0.elf"),
        })
    elif args.action == "export":
        export(directory, WORK / "full/inputs" / args.label)
    else:
        project = WORK / "full"
        if not (project / "hardware").exists():
            # Clone readonly qualified hardware and the control receipt into a private directory.
            shutil.copytree(REFERENCE / "full/hardware", project / "hardware", symlinks=True)
            retained = project / "attempts/baseline-a01"
            retained.mkdir(parents=True)
            shutil.copyfile(REFERENCE / "full/attempts/baseline-a01/validation.json",
                            retained / "validation.json")
        run("tools/cvw/post_x5/stage4_validation/run_full.py",
            project, args.label, args.attempt, "--local-build")


if __name__ == "__main__":
    main()
