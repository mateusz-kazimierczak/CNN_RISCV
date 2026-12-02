"""Package verified local diagnostic runs for the complete observation and report."""

import argparse
from pathlib import Path
import platform
import shutil
import subprocess
from stage3_run import HARDWARE, SIMS, digest, read, require, write

FORMS=("xlbpi","xlhpi","xlwpi","xldpi","xlbupi","xlhupi","xlwupi","xsbpi","xshpi","xswpi","xsdpi")


def collect(local, target, previous):
    target.mkdir(parents=True, exist_ok=False)
    runs=target/"runs"
    runs.mkdir()
    jobs, simulators = {}, {}
    for label,hw in HARDWARE.items():
        work=local/label
        raw=read(work/"runs/run.json")
        verification=read(work/"verification.json")
        require(verification["status"] == raw["status"] == "PASS" and
                verification["exact_spike_retirements"] == verification["exact_rtl_retirements"], "incomplete mnemonic validation")
        sim=raw["simulator_sha256"]
        require(sim==verification["simulator_sha256"]==simulators.setdefault(hw,sim),"simulator identity")
        integration=raw["integration"].copy()
        original=read(previous/"receipts"/hw/"run.json")["integration"]
        extra_source=integration.pop("diagnostic_generator_sha256")
        require(extra_source==digest(Path(__file__).with_name("stage3_diagnostic.py")),"diagnostic generator changed")
        include="testbench/post_x5_events.svh"
        rebuilt=work/"overlay"/include
        require(integration["files_sha256"][include] == digest(rebuilt), "diagnostic source identity")
        original_include=local/("hardware-"+hw)/"tools/cvw/post_x5/events.svh"
        require(integration.pop("original_profile_sha256")==original["files_sha256"][include]==digest(original_include), "historical observer")
        # Remove only the eleven per-funct3 event declarations and compare every other byte.
        lines=rebuilt.read_bytes().splitlines(keepends=True)
        removed=[s for s in lines if any(s.startswith(f"  X({name},".encode()) for name in FORMS)]
        require(len(removed)==len(FORMS) and b"".join(s for s in lines if s not in removed)==original_include.read_bytes(), "unexpected observer changes")
        integration["files_sha256"][include]=original["files_sha256"][include]
        require(integration==original,"hardware/configuration/other testbench identity changed")
        shutil.copytree(work/"runs",runs/label)
        shutil.copyfile(work/"verification.json",runs/label/"mnemonic-verification.json")
        jobs[label]=dict(status="PASS",command=raw["command"],original_simulator_sha256=SIMS[hw],
                         receipt=f"runs/{label}/run.json",source_observer_sha256=digest(rebuilt))
    for f in ("events.json","custom-metrics.json","output.bin","metrics.json","mnemonic-verification.json"):
        if f!="mnemonic-verification.json":
            require(digest(runs/"D1"/f)==digest(runs/"D1-repeat"/f),f"repeat differs for {f}")
    formula=Path("/opt/homebrew/Cellar/verilator/5.046/.brew/verilator.rb")
    write(target/"run_manifest.json",dict(status="PASS",d1_repeat_exact=True,jobs=jobs,
          series="macos_per_mnemonic",platform=platform.platform(),simulator_sha256=simulators,
          wally_revision="712ee9719467e9e9987cebd55926ae8e01b08770",verilator_release="v5.046",
          verilator_release_source_sha256="002bc6d92b203eb8b4612e1d198d8108517d4ec9859e131ef328015352fe6d0c",
          verilator_formula_sha256=digest(formula),verilator_bin_sha256=digest(Path("/opt/homebrew/Cellar/verilator/5.046/bin/verilator_bin")),
          compiler=subprocess.check_output(["clang++","--version"],text=True).splitlines()[0],
          start_commit="0d947879305e94d10a9d38e1b6269173d3202de6"))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for key in ("local","target","previous"): p.add_argument(key,type=Path)
    a=p.parse_args()
    collect(a.local,a.target,a.previous)
