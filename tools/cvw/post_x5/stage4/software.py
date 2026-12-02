"""Generate an opt-in X5 variant and collect its complete software correctness evidence."""

import argparse
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
from tools.hardware_experiments import flags, stages
from tools.run_software_experiments import verify_correctness
from compiler.build_evidence import digest

WORK = ROOT / "build/experiments/post-x5/stage-4"


def run(*args):
    cmd = [sys.executable, *map(str, args)]
    print("+", *cmd, flush=True)
    subprocess.run(cmd, cwd=ROOT, check=True, timeout=3600)


def generate(label, tiles=None):
    directory = WORK / label
    opts = flags(stages()[-1])
    p, c = (label if tiles is None else "2x4").split("x")
    opts[opts.index("--pointwise-pixels") + 1] = p
    opts[opts.index("--pointwise-block") + 1] = c
    for node, tile in (tiles or {}).items():
        opts += ["--pointwise-tile", f"{node}:{tile.replace('x', ':')}"]
    run(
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
    run("tools/build_a0.py", "build", "--generated-dir", directory, "--kind", "rv64")


def verify(label):
    directory = WORK / label
    for kind in ("native", "capture", "sanitized"):
        for verb in ("build", "compare"):
            run("tools/build_a0.py", verb, "--kind", kind, "--generated-dir", directory)
    verified = verify_correctness(directory)
    run("tools/xqmac8/full_input.py", "--generated-dir", directory)
    run(
        "tools/profile_compiler.py",
        "run",
        "--build-manifest",
        directory / "rv64/build.json",
        "--checkpoint",
        "Stage4-" + label,
        "--output-root",
        directory / "full-profiles",
        "--results-dir",
        directory / "full-summary",
    )
    (directory / "verification.json").write_text(
        json.dumps(
            dict(verification=verified, elf_sha256=digest(directory / "rv64/a0.elf")),
            indent=2,
        )
        + "\n"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["generate", "verify"])
    parser.add_argument("label")
    parser.add_argument("--selection", type=Path)
    args = parser.parse_args()
    if args.action == "generate":
        generate(
            args.label,
            json.loads(args.selection.read_text())["overrides"]
            if args.selection
            else None,
        )
    else:
        verify(args.label)
