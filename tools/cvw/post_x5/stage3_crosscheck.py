"""Prove supplemental per-mnemonic counters preserve each original WSL window."""

import argparse
from pathlib import Path
import shutil
from stage3_run import HARDWARE, digest, read, require, write


def compare(local, primary):
    manifest=read(local/"run_manifest.json")
    require(manifest["status"]=="PASS" and manifest["d1_repeat_exact"], "local matrix incomplete")
    result={}
    for label in HARDWARE:
        checker=local/"runs"/label
        ref=primary/"receipts"/label
        base=read(ref/"events.json")
        extra=read(checker/"events.json")
        require(extra["geometry"]==base["geometry"], "geometry")
        require(len(extra["units"])==len(base["units"])==64, "unit count")
        for expected, actual in zip([base["total"],*base["units"]], [extra["total"],*extra["units"]]):
            require(expected == {k:actual[k] for k in expected}, f"{label} original event/attribution changed")
        require((ref/"output.bin").read_bytes()==(checker/"output.bin").read_bytes(), "output bytes")
        for f in ("metrics.json","custom-metrics.json", *(("bank-metrics.json",) if label=="X4" else ())):
            require(read(ref/f)==read(checker/f),f"{label} {f}")
        ver=read(checker/"mnemonic-verification.json")
        dest=primary/"mnemonic_receipts"/label
        dest.mkdir(parents=True,exist_ok=True)
        for f in checker.iterdir():
            if f.is_file():
                shutil.copyfile(f, dest/f.name)
        result[label]=dict(status="PASS",exact_rtl_retirements=ver["exact_rtl_retirements"],
                           reference_event_sha256=digest(ref/"events.json"), diagnostic_event_sha256=digest(checker/"events.json"),
                           matched_windows=65, original_events_per_window=len(base["total"]),
                           diagnostic_simulator_sha256=ver["simulator_sha256"],wsl_simulator_sha256=ver["original_simulator_sha256"])
    write(primary/"mnemonic_crosscheck.json",result)
    shutil.copyfile(local/"run_manifest.json",primary/"mnemonic_run_manifest.json")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("local",type=Path)
    p.add_argument("primary",type=Path)
    a=p.parse_args()
    compare(a.local,a.primary)
