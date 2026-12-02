"""Stage 6 isolated software and replay builds, using the Stage 4 measurement protocol."""

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
from tools.cvw.post_x5.stage4 import replay, software
from tools.hardware_experiments import flags, stages

WORK = ROOT / "build/experiments/post-x5/stage-6"
RESULTS = ROOT / "results/experiments/post-x5/stage-6"
STAGE4 = ROOT / "results/experiments/post-x5/stage-4"
TILES = {
    int(k): v
    for k, v in json.loads((STAGE4 / "tile_selection.json").read_text())[
        "overrides"
    ].items()
}
NODES = sorted({*TILES, 7, 11, 16})
SCREEN = [4, 9, 14, 23, 32, 42, 57, 58, 7, 11, 16, 36, 20]
REMAIN = [node for node in NODES if node not in SCREEN]
replay.WORK = software.WORK = WORK


def generate(label, policy, tile):
    opts = flags(stages()[-1])
    for node in NODES:
        t = TILES.get(node, "2x4") if tile == "mixed" else tile
        if t != "2x4":
            opts += ["--pointwise-tile", f"{node}:{t.replace('x', ':')}"]
    if policy:
        for node, schedule in policy.items():
            opts += ["--pointwise-schedule", f"{node}:{schedule}"]
    directory = WORK / label
    if directory.exists():
        raise FileExistsError(directory)
    software.run(
        "-m",
        "compiler",
        "generate",
        "models/efficientnet-lite0-int8.tflite",
        "--config",
        "X5",
        "--output-dir",
        directory,
        *opts,
    )
    software.run(
        "tools/build_a0.py", "build", "--generated-dir", directory, "--kind", "rv64"
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=["generate", "prepare", "measure", "verify"])
    p.add_argument("label")
    p.add_argument("--policy", type=Path)
    p.add_argument("--tile", choices=["mixed", "4x2", "2x4"], default="mixed")
    p.add_argument("--batch", choices=["screen", "remaining"], default="screen")
    p.add_argument("--attempt", default="rtl-a01")
    args = p.parse_args()
    if args.action == "generate":
        policy = (
            json.loads(args.policy.read_text())
            if args.policy
            else {n: args.label for n in NODES}
        )
        generate(args.label, policy, args.tile)
    elif args.action == "verify":
        directory = WORK / args.label
        verified = software.verify_correctness(directory)
        software.run("tools/xqmac8/full_input.py", "--generated-dir", directory)
        software.run(
            "tools/profile_compiler.py",
            "run",
            "--build-manifest",
            directory / "rv64/build.json",
            "--checkpoint",
            f"Stage6-{args.label}",
            "--output-root",
            directory / "full-profiles",
            "--results-dir",
            directory / "full-summary",
        )
        replay.write(
            directory / "verification.json",
            dict(
                verification=verified,
                elf_sha256=replay.digest(directory / "rv64/a0.elf"),
            ),
        )
    else:
        work = WORK / "replay" / args.label / args.batch
        try:
            if args.action == "prepare":
                replay.prepare(
                    args.label, work, SCREEN if args.batch == "screen" else REMAIN
                )
            else:
                replay.measure(work, args.attempt)
        except Exception as exc:
            out = work if args.action == "prepare" else work / args.attempt
            if out.is_dir() and not isinstance(exc, FileExistsError):
                replay.write(out / "status.json", dict(state="FAIL", reason=str(exc)))
            raise


if __name__ == "__main__":
    main()
