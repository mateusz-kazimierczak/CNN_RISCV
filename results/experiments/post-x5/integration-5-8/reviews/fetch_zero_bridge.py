"""Transfer one completed bridge attempt to a private temporary folder and publish only verified receipts."""

import argparse
from io import BytesIO
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
import tarfile
from types import SimpleNamespace
import sys

# These scripts live beside published evidence. Keep interpreter caches out of its inventory.
sys.dont_write_bytecode = True
from review_zero_bridge import main as review

FILES = [
    "status.json",
    "validation.json",
    "inputs/capture.json",
    "inputs/contract.json",
    "inputs/units.txt",
    "inputs/units.json",
    "runs/metrics.json",
    "runs/custom-metrics.json",
    "runs/bank-metrics.json",
    "runs/events.json",
    "runs/output.bin",
    "runs/run.json",
    "runs/simulation.log",
]


def main(args):
    if not re.fullmatch(r"/[a-zA-Z0-9/_-]+", args.project):
        raise ValueError("invalid WSL project")
    ssh = [
        "ssh",
        "-o",
        "BatchMode=yes",
        "-o",
        "LogLevel=ERROR",
        "-o",
        "ConnectTimeout=20",
        "-T",
        args.host,
    ]
    remote = f"{args.project}/attempts/{args.attempt}"
    dest = args.output / "zero-bridge"
    dest.mkdir(parents=True, exist_ok=True)
    final = dest / args.attempt
    if final.exists():
        raise ValueError("already published: " + str(final))
    runner = "wsl.exe -d Ubuntu-22.04 --exec bash -s"
    result = subprocess.run(
        [*ssh, runner],
        input=(
            "set -eu\ncd "
            + remote
            + '\npython3 -c \'import json; assert json.load(open("status.json"))["status"]=="PASS"\'\n'
            + "tar czf - "
            + " ".join(FILES)
            + "\n"
        ).encode(),
        check=True,
        capture_output=True,
        timeout=180,
    )
    with TemporaryDirectory(dir=dest) as temporary:
        root = Path(temporary) / args.attempt
        root.mkdir()
        with tarfile.open(fileobj=BytesIO(result.stdout), mode="r:gz") as bundle:
            if sorted(bundle.getnames()) != sorted(FILES) or not all(i.isfile() for i in bundle):
                raise ValueError("unexpected archive contents")
            bundle.extractall(root, filter="data")
        first, repeat = (
            (root, None) if args.attempt == "layer-64-a01" else (dest / "layer-64-a01", root)
        )
        checked = review(
            SimpleNamespace(stage5=args.stage5, stage6=args.stage6, first=first, repeat=repeat)
        )
        root.rename(final)
    receipt = (
        args.output
        / "reviews"
        / ("stock-zero-primary.json" if repeat is None else "stock-zero-repeat.json")
    )
    with receipt.open("x") as stream:
        json.dump(checked, stream, indent=2)
        stream.write("\n")
    print(json.dumps(checked))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--host", required=True)
    p.add_argument("--project", required=True)
    p.add_argument("--stage5", type=Path, required=True)
    p.add_argument("--stage6", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("attempt", choices=("layer-64-a01", "layer-64-repeat-a01"))
    main(p.parse_args())
