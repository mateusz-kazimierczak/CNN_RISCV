"""Fetch compact post-X5 receipts from the WSL experiment directory."""

import argparse
import base64
import io
import json
import re
import subprocess
import sys
import tarfile
from pathlib import Path

from tools.cvw.post_x5.stage1 import ROOT

REMOTE = """
import base64
import io
import sys
import tarfile
from pathlib import Path

project, label, stage = sys.argv[1:]
root = Path.home() / project / 'build/experiments/post-x5' / f'stage-{stage}' / label
if not (root / 'run_manifest.json').is_file():
    raise SystemExit('attempt has no supervisor manifest')
archive = io.BytesIO()
patterns = (
    'run_manifest.json', 'supervisor.log', 'x5-units.*', 'x5-invoke.disasm',
    'overlays/*/integration.json', 'runs/*.log', 'runs/*/*.log',
    'runs/*/*.json', 'runs/*/output.bin', 'smoke*/*/verification.json',
    'smoke*/*/events.json', 'smoke*/*/correct.log', 'smoke*/*/correct-output.bin',
    'directed/*.S', 'directed/verification.json', 'directed/*/events.json',
    'directed/*/verification.json', 'directed/*/correct.log',
    'cache_configurations.json', 'configs/*.vh', 'repeat.log',
    'fixtures/*.S', 'fixtures/*.log', 'fixtures/*/events.json',
    'fixtures/*/verification.json', 'fixtures/*/correct.log', 'fixtures/*/correct-output.bin',
)
with tarfile.open(fileobj=archive, mode='w:gz') as tar:
    for file in sorted({p for pattern in patterns for p in root.glob(pattern)}):
        if file.is_file() and not file.is_symlink():
            tar.add(file, arcname=str(file.relative_to(root)), recursive=False)
print(base64.b64encode(archive.getvalue()).decode())
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", required=True)
    parser.add_argument("--project", required=True, help="isolated WSL project path relative to its home")
    parser.add_argument("--label", required=True)
    parser.add_argument("--stage", type=int, choices=(1, 2), default=1)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    project = Path(args.project)
    if project.is_absolute() or ".." in project.parts or not re.fullmatch(r"[A-Za-z0-9_./-]+", args.project):
        parser.error("project must be a safe relative WSL path")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", args.label) or args.label in (".", ".."):
        parser.error("invalid attempt label")
    output = args.output.resolve()
    if output.exists():
        parser.error("use a fresh output directory for each snapshot")
    script = f"python3 - '{args.project}' '{args.label}' '{args.stage}' <<'POST_X5'\n{REMOTE}\nPOST_X5\n"
    result = subprocess.run(
        [sys.executable, str(ROOT / "tools/cvw_remote.py"), "--host", args.host],
        input=script, stdout=subprocess.PIPE, text=True, check=True, timeout=60,
    )
    archive = base64.b64decode(result.stdout.strip(), validate=True)
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
        if sum(member.size for member in tar.getmembers()) > 25 * 2**20:
            raise ValueError("receipt archive unexpectedly large")
        output.mkdir(parents=True)
        for member in tar.getmembers():
            path = Path(member.name)
            if not member.isfile() or path.is_absolute() or ".." in path.parts:
                raise ValueError(f"unexpected receipt archive entry {member.name}")
            dest = output / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(tar.extractfile(member).read())
    manifest = json.loads((output / "run_manifest.json").read_text())
    print(f"{output}: {manifest['status']}")


if __name__ == "__main__":
    main()
