"""Publish distinct content-checked Stage 6 exports into a private WSL bridge workspace."""

import argparse
from pathlib import Path
import shlex
import sys
from build import digest, read, require, save
from remote import remote, upload
from full import INPUT_SHA, OUTPUT_SHA

ROOT = Path(__file__).resolve().parents[4]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
from tools.profile_compiler import verify_capture
from tools.profile_spike import Elf

FILES = [
    "X5.elf",
    "contract.json",
    "capture.json",
    "units.json",
    "units.txt",
    "expected-output.bin",
]


def stage(stage6, host, destination, policies, manifest):
    out = {}
    for policy in policies:
        source = stage6 / "full/inputs" / policy
        require(
            set(f.name for f in source.iterdir()) == set(FILES),
            "unexpected export contents",
        )
        audit = read(source / "capture.json")
        contract = read(source / "contract.json")
        item = contract["X5"]
        require(
            item["capture_id"] == audit["capture_id"]
            and item["elf_sha256"] == digest(source / "X5.elf")
            and contract["expected_output_sha256"]
            == digest(source / "expected-output.bin")
            == OUTPUT_SHA
            and audit["input_sha256"] == INPUT_SHA
            and digest(source / "units.txt") == audit["unit_map_sha256"]
            and digest(source / "units.json") == audit["metadata_sha256"],
            "unbound export",
        )
        cap = stage6 / policy / "full-profiles" / audit["capture_id"]
        _, evidence, _, _, _, _, roi, units, _ = verify_capture(cap)
        require(
            digest(cap / "input.bin") == INPUT_SHA
            and digest(cap / "expected-output.bin") == OUTPUT_SHA
            and roi["total"] == int(item["expected_instructions"])
            and roi["entry"] == int(item["entry"], 16)
            and roi["return_pc"] == int(item["return"], 16)
            and len(units) == 64
            and all(
                (v["entry"], v["return_pc"], v["total"])
                == (u["entry"], u["return_pc"], u["instructions"])
                for v, u in zip(units, read(source / "units.json"), strict=True)
            ),
            "archive boundaries or independent per-unit instructions",
        )
        frozen = (
            cap
            / "build_evidence"
            / evidence["files"][evidence["build"]["binary"]]["blob"]
        )
        require(digest(frozen) == item["elf_sha256"], "capture and export differ")
        hashes = {f: digest(source / f) for f in FILES}
        target = destination + "/exports/" + policy
        exists = remote(
            host,
            "test -d " + shlex.quote(target) + " && echo existing || echo fresh",
            capture_output=True,
        ).stdout.strip()
        if exists == "fresh":
            stagepath = target + ".pending"
            remote(host, "test ! -e " + shlex.quote(stagepath))
            upload(host, stagepath, [source / f for f in FILES])
        else:
            stagepath = target
        lines = "\n".join(f"{hashes[f]}  {f}" for f in FILES)
        remote(
            host,
            "cd "
            + shlex.quote(stagepath)
            + "\nsha256sum -c <<'CHECK'\n"
            + lines
            + "\nCHECK\n",
        )
        if stagepath != target:
            remote(host, "mv -T " + shlex.quote(stagepath) + " " + shlex.quote(target))
        out[policy] = dict(
            status="STAGED",
            pending="reviewed selection and matched zero measurement",
            files=hashes,
            capture_id=audit["capture_id"],
            verified_spike_units=64,
            invocation_instructions=roi["total"],
            remote_export=target,
            source_capture_sha256=digest(cap / "manifest.json"),
        )
    save(manifest, out)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage6", type=Path)
    p.add_argument("host")
    p.add_argument("destination")
    p.add_argument("manifest", type=Path)
    p.add_argument("policies", nargs="+")
    a = p.parse_args()
    stage(a.stage6.resolve(), a.host, a.destination, a.policies, a.manifest)
