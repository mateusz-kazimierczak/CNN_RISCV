"""Screen footprint-pruned pointwise macro blocks on frozen scheduled replay windows."""

import argparse
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

from tools.cvw.post_x5.stage4 import replay, software
from tools.cvw.post_x5.stage4_validation.export_full import export
from tools.hardware_experiments import flags, stages

WORK = ROOT / "build/experiments/post-x5/stage-11"
HIST = ROOT / "results/experiments/post-x5"
NODES = (7, 11, 16, 20, 32, 36, 58)
LABELS = ("control", "small", "roomy")


def settings(label):
    reference = replay.read(WORK / "control/kernel_plan.json")
    budget = 8192 if label == "small" else 16384
    candidates = ((8, 8), (8, 16), (16, 8), (16, 16), (16, 32), (32, 16), (32, 32))
    shapes = {}
    for node in NODES:
        geometry = reference["nodes"][node]["geometry"]
        cin = geometry["input_shape"][-1]
        cout = geometry["output_shape"][-1]
        admissible = [(pixels, channels) for pixels, channels in candidates
                      if channels < cout and cin * (pixels + channels) + pixels * channels
                      <= 0.75 * budget]
        if admissible:
            shapes[node] = max(admissible, key=lambda pair: (pair[0] * pair[1], pair[0]))
    return shapes


def run(*args):
    subprocess.run([sys.executable, *map(str, args)], cwd=ROOT, check=True)


def generate(label, selected=None, residual=None):
    dest = WORK / label
    config = WORK / (label + ".json")
    config.write_text(json.dumps(settings(label) if selected is None else selected, indent=2) + "\n")
    opts = flags(stages()[-1])
    tiles = replay.read(HIST / "stage-4/tile_selection.json")["overrides"]
    policy = replay.read(HIST / "stage-6/software/layer/manifest.json")["pointwise_schedules"]
    for node, tile in tiles.items():
        if tile != "2x4":
            opts.extend(["--pointwise-tile", f"{node}:{tile.replace('x', ':')}"])
    for node, schedule in policy.items():
        opts.extend(["--pointwise-schedule", f"{node}:{schedule}"])
    if residual:
        opts.extend(["--residual-policy", residual])
    run("-m", "compiler", "generate", "models/efficientnet-lite0-int8.tflite",
        "--config", "X5", "--pointwise-macros", config, "--output-dir", dest, *opts)
    run("tools/build_a0.py", "build", "--generated-dir", dest, "--kind", "rv64")
    for kind in ("native", "capture", "sanitized"):
        for action in ("build", "compare"):
            run("tools/build_a0.py", action, "--generated-dir", dest, "--kind", kind)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("generate", "prepare", "measure", "profile", "export"))
    parser.add_argument("label")
    parser.add_argument("--macros", type=Path)
    parser.add_argument("--residual", type=Path)
    parser.add_argument("--export", type=Path)
    args = parser.parse_args()
    if args.label in (".", "..") or Path(args.label).name != args.label:
        parser.error("label must name one private experiment")
    replay.WORK = WORK
    target = WORK / "replay" / args.label
    if args.action == "generate":
        generate(args.label, replay.read(args.macros)["policy"] if args.macros else None,
                 args.residual)
    elif args.action == "prepare":
        replay.prepare(args.label, target, NODES)
    elif args.action == "measure":
        replay.measure(target, "rtl-a01")
    elif args.action == "profile":
        directory = WORK / args.label
        correctness = software.verify_correctness(directory)
        run("tools/profile_compiler.py", "run", "--build-manifest", directory / "rv64/build.json",
            "--checkpoint", "Stage11-" + args.label, "--output-root", directory / "full-profiles",
            "--results-dir", directory / "full-summary")
        replay.write(directory / "verification.json", {
            "verification": correctness, "elf_sha256": replay.digest(directory / "rv64/a0.elf")})
    elif args.export:
        export(WORK / args.label, args.export)
    else:
        parser.error("export requires --export DEST")


if __name__ == "__main__":
    main()
