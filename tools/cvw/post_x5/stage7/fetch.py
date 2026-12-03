"""Collect compact immutable stage receipts from the WSL project. Generated ELFs stay on the host."""

import argparse
import base64
import gzip
import io
import json
from pathlib import Path
import shlex
import sys
import tarfile
from remote import remote

ROOT = Path(__file__).resolve().parents[4]
OUT = ROOT / "results/experiments/post-x5/stage-7"


def archive(host, project, names):
    cmd = (
        "cd "
        + shlex.quote(project)
        + "\ntar -czf - -- "
        + " ".join(shlex.quote(x) for x in names)
        + " | base64 -w0\n"
    )
    reply = remote(host, cmd, capture_output=True)
    return tarfile.open(
        fileobj=io.BytesIO(base64.b64decode(reply.stdout, validate=True)), mode="r:gz"
    )


def collect(host, project, mode, names, dest_root=OUT):
    files = {}
    for n in names:
        if mode == "hardware":
            prefix = f"builds/{n}"
            for f in ["build.json", "overlay/integration.json"]:
                files[f"{prefix}/{f}"] = f"hardware/{n}/{Path(f).name}"
            config = (
                "arch_project_rv64imc"
                if n.startswith("B1-")
                else "arch_project_xdwmac8"
            )
            files[f"{prefix}/overlay/config/{config}/config.vh"] = (
                f"hardware/{n}/config.vh"
            )
            prefix = f"proofs-a02/{n}"
            files[f"{prefix}/qualification.json"] = f"fixtures/{n}/qualification.json"
            for case in ["cache-cold", "cache-warm", "cache-independent", "eviction"]:
                for f in [
                    "fixture.json",
                    "simulation.log",
                    "metrics.json",
                    "events.json",
                    "beats.csv",
                    "output.bin",
                ]:
                    files[f"{prefix}/{case}/{f}"] = f"fixtures/{n}/{case}/{f}"
        else:
            prefix = f"attempts/{n}"
            run_files = [
                "run.json",
                "events.json",
                "metrics.json",
                "output.bin",
                "simulation.log",
            ]
            if not n.startswith("B1-"):
                run_files.extend(["custom-metrics.json", "bank-metrics.json"])
            for f in [
                "status.json",
                "validation.json",
                *("runs/" + k for k in run_files),
                *(
                    "inputs/" + k
                    for k in [
                        "capture.json",
                        "contract.json",
                        "units.txt",
                        "units.json",
                    ]
                ),
            ]:
                files[f"{prefix}/{f}"] = f"receipts/{n}/{f}"
    with archive(host, project, list(files)) as arc:
        members = arc.getmembers()
        if sorted(item.name for item in members) != sorted(files):
            raise ValueError("archive contents differ from requested receipt set")
        for item in members:
            if not item.isfile() or item.name not in files:
                raise ValueError(item.name)
            data = arc.extractfile(item).read()
            dest = dest_root / files[item.name]
            if dest.name == "beats.csv":
                data = gzip.compress(data, mtime=0)
                dest = dest.with_suffix(".csv.gz")
            dest.parent.mkdir(parents=True, exist_ok=True)
            if dest.exists() and dest.read_bytes() != data:
                raise ValueError(f"changed retained evidence {dest}")
            if not dest.exists():
                dest.write_bytes(data)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("host")
    p.add_argument("project")
    p.add_argument("mode", choices=["hardware", "runs"])
    p.add_argument("names", nargs="+")
    a = p.parse_args()
    collect(a.host, a.project, a.mode, a.names)
