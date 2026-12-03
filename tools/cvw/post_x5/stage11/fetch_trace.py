"""Fetch the completed private WSL trace and its hashed validation inputs."""

import argparse
import base64
import hashlib
from pathlib import Path
import shlex
import shutil
import subprocess
import sys

STAGE7 = Path(__file__).resolve().parents[1] / "stage7"
sys.path.insert(0, str(STAGE7))
from fetch import archive
from remote import remote

RUN = "attempts/layer-16k-trace-a01/runs"
TRACE = RUN + "/events.json.trace.gz"
FILES = {RUN + "/" + name: name for name in (
    "run.json", "events.json", "output.bin", "metrics.json", "simulation.log",
    "custom-metrics.json", "bank-metrics.json",
)}
FILES.update({
    "builds/X5-k16-l0/build.json": "build.json",
    "builds/X5-k16-l0/overlay/integration.json": "integration.json",
})


def fetch(host, project, dest):
    dest.mkdir(parents=True, exist_ok=True)
    with archive(host, project, list(FILES)) as bundle:
        members = bundle.getmembers()
        if sorted(item.name for item in members) != sorted(FILES):
            raise ValueError("incomplete trace receipt archive")
        for item in members:
            if not item.isfile():
                raise ValueError("unexpected archive member")
            with bundle.extractfile(item) as source, (dest / FILES[item.name]).open("wb") as target:
                shutil.copyfileobj(source, target)

    raw = str(Path(project) / TRACE)
    expected = remote(host, "sha256sum " + shlex.quote(raw), capture_output=True).stdout.split()[0]
    command = ["ssh", "-T", "-o", "BatchMode=yes", host,
               "wsl.exe -d Ubuntu-22.04 --exec base64 -w 76 " + shlex.quote(raw)]
    digest = hashlib.sha256()
    target = dest / "events.json.trace.gz"
    tmp = target.with_suffix(".partial")
    with subprocess.Popen(command, stdout=subprocess.PIPE) as proc, tmp.open("wb") as sink:
        for line in proc.stdout:
            data = base64.b64decode(line.strip(), validate=True)
            digest.update(data)
            sink.write(data)
        if proc.wait() or digest.hexdigest() != expected:
            raise ValueError("trace transfer or SHA-256 failed")
    tmp.replace(target)
    return expected


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host")
    parser.add_argument("project")
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    print(fetch(args.host, args.project, args.destination))
