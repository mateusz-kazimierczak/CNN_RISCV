"""Copy named stage-private files using the established Windows SSH/WSL transport."""

import argparse
import base64
import hashlib
import io
from pathlib import Path
import re
import shlex
import subprocess
import tarfile


def remote(host, script, **kw):
    return subprocess.run(
        [
            "ssh",
            "-T",
            "-o",
            "BatchMode=yes",
            host,
            "wsl.exe -d Ubuntu-22.04 --exec bash -s",
        ],
        input="set -euo pipefail\n" + script,
        text=True,
        check=True,
        **kw,
    )


def upload(host, destination, files):
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w:gz") as archive:
        for file in files:
            archive.add(file, arcname=file.name, recursive=False)
    payload = base64.b64encode(stream.getvalue()).decode()
    dest = shlex.quote(destination)
    remote(
        host,
        f"umask 077\nmkdir -p {dest}\nbase64 -d <<'PAYLOAD' | tar xz -C {dest}\n{payload}\nPAYLOAD\n",
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("host")
    p.add_argument("destination")
    p.add_argument("files", nargs="+", type=Path)
    args = p.parse_args()
    upload(args.host, args.destination, args.files)
