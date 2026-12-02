"""Stage, launch, inspect and collect one isolated Stage 4 full-model RTL attempt."""

import argparse
import base64
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import subprocess
import tarfile

ROOT = Path(__file__).resolve().parents[4]
WORK = ROOT / "build/experiments/post-x5/stage-4"
HERE = Path(__file__).resolve().parent


def bundle(files):
    buf = BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as t:
        for name, path in files.items():
            t.add(path, arcname=name, recursive=False)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def main(args):
    for item in (args.variant, args.attempt):
        if not re.fullmatch(r"[A-Za-z0-9_-]+", item):
            raise ValueError("invalid label")
    if not re.fullmatch(r"/[A-Za-z0-9/_-]+", args.project) or not re.fullmatch(
        r"[A-Za-z0-9][A-Za-z0-9.@:-]*", args.host
    ):
        raise ValueError("invalid host or project")
    project = args.project
    target = f"{project}/attempts/{args.attempt}"
    target_inputs = f"{project}/inputs/{args.variant}"
    ssh = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=20", "-T", args.host]

    def remote(script):
        return subprocess.run(
            [*ssh, "wsl.exe -d Ubuntu-22.04 --exec bash -s"],
            input="set -eu\n" + script,
            capture_output=True,
            text=True,
            timeout=240,
            check=True,
        ).stdout

    if args.action in ("setup", "upload"):
        if args.action == "setup":
            files = {p: HERE / p for p in ["setup_full.sh", "run_full.py"]}
            dest = project + "/runner"
            then = f"bash {dest}/setup_full.sh {project} /home/mat/code/arch_project-post-x5-s1-20261202-a05 stage1-20261202-a05"
        else:
            files = {
                p.name: p
                for p in (WORK / "full-inputs" / args.variant).iterdir()
                if p.is_file()
            }
            dest = target_inputs
            then = "true"
        payload = bundle(files)
        # Atomic input publication. No data are written into an earlier completed attempt.
        print(
            remote(f"""mkdir -p {project}/inputs
test ! -e {dest}
stage=$(mktemp -d {project}/upload.XXXXXXXX)
base64 -d <<'PAYLOAD' | tar xz -C "$stage"
{payload}
PAYLOAD
mv -T "$stage" {dest}
{then}
""")
        )
    elif args.action == "launch":
        worker = (HERE / "run_full.py").read_bytes()
        checksum = sha256(worker).hexdigest()
        remote_worker = f"{project}/runner/{checksum}.py"
        encoded_worker = base64.b64encode(worker).decode("ascii")
        remote(f"""test ! -e {target}
stage=$(mktemp {project}/runner/worker.XXXXXXXX)
base64 -d <<'PYTHON' > "$stage"
{encoded_worker}
PYTHON
echo "{checksum}  $stage" | sha256sum -c -
mv -f "$stage" {remote_worker}
""")
        command = f"wsl.exe -d Ubuntu-22.04 --exec python3 {remote_worker} {project} {args.variant} {args.attempt}"
        ps = (
            "$ErrorActionPreference='Stop'; $r=Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{CommandLine='"
            + command
            + "'}; $r | Select-Object ReturnValue,ProcessId | ConvertTo-Json -Compress"
        )
        encoded = base64.b64encode(ps.encode("utf-16le")).decode()
        r = subprocess.run(
            [
                *ssh,
                "powershell.exe -NoProfile -NonInteractive -EncodedCommand " + encoded,
            ],
            capture_output=True,
            text=True,
            check=True,
            timeout=90,
        )
        result = json.loads(r.stdout)
        if result["ReturnValue"] or not result["ProcessId"]:
            raise ValueError(result)
        out = WORK / "full-launch"
        out.mkdir(exist_ok=True)
        (out / (args.attempt + ".json")).write_text(
            json.dumps(dict(command=command, **result), indent=2) + "\n"
        )
        print(result)
    elif args.action == "status":
        print(
            remote(
                f"cat {target}/status.json; if test -f {target}/runs/simulation.log; then tail -3 {target}/runs/simulation.log; fi"
            )
        )
    else:
        data = remote(
            f"cd {target} && tar czf - status.json runs inputs/contract.json inputs/capture.json inputs/units.json inputs/units.txt | base64 -w 0"
        )
        out = ROOT / "results/experiments/post-x5/stage-4/full-rtl" / args.attempt
        out.mkdir(parents=True, exist_ok=False)
        with tarfile.open(
            fileobj=BytesIO(base64.b64decode(data.strip(), validate=True)), mode="r:gz"
        ) as t:
            t.extractall(out, filter="data")
        print((out / "status.json").read_text())


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("setup", "upload", "launch", "status", "collect"))
    p.add_argument("--host", required=True)
    p.add_argument(
        "--project", default="/home/mat/code/arch_project-post-x5-s4-full-20261202"
    )
    p.add_argument("--variant", default="2x4")
    p.add_argument("--attempt", default="baseline-a01")
    args = p.parse_args()
    try:
        main(args)
    except subprocess.CalledProcessError as e:
        raise SystemExit(
            f"remote process failed ({e.returncode}): {e.stderr or e.stdout}"
        )
