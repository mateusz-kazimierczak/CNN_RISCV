"""Add simulation-only per-funct3 retirement counters to the verified Stage 1 observer."""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from types import SimpleNamespace

from stage3_run import digest, read, require, write

LOADS = ("xlbpi","xlhpi","xlwpi","xldpi","xlbupi","xlhupi","xlwupi")
STORES = ("xsbpi","xshpi","xswpi","xsdpi")


def prepare(hardware, repo, checkpoint):
    from tools.cvw.post_x5 import stage1
    reference = read(repo / f"results/experiments/post-x5/stage-1/receipts/{checkpoint}/run.json")
    family = {"X3":"full-postinc","X4":"full-dwmac"}[checkpoint]
    archive = read(repo / f"results/cvw/{family}/summary.json")["runs"][checkpoint]["integration"]
    overlay = hardware / "overlay"
    stage1.prepare_overlay(checkpoint, overlay, archive)
    identity = overlay / "integration.json"
    integration = read(identity)
    require(integration == reference["integration"], "reconstructed observer differs from original")
    name = "testbench/post_x5_events.svh"
    source = overlay / name
    src = source.read_text()
    mark = "  X(xdwmac8, project_commit"
    require(src.count(mark) == 1, "event insertion point missing")
    extra = []
    for opcode, names in ((0x2b, LOADS), (0x7b, STORES)):
        for funct3, mnemonic in enumerate(names):
            mask = (funct3 << 12) | opcode
            extra.append(f"  X({mnemonic}, project_commit && (InstrM & 32'h0000707f) == 32'h{mask:08x})")
    source.write_text(src.replace(mark, (" " + chr(92) + "\n").join(extra) + " " + chr(92) + "\n" + mark))
    integration["files_sha256"][name] = digest(source)
    integration["original_profile_sha256"] = reference["integration"]["files_sha256"][name]
    integration["diagnostic_generator_sha256"] = digest(Path(__file__))
    write(identity, integration)
    env = dict(os.environ, WALLY=str(overlay), RISCV=str(hardware / ".deps"),
               SDKROOT=subprocess.check_output(["xcrun","--show-sdk-path"], text=True).strip())
    cmd = ["gmake","-C",str(overlay / "sim/verilator"), "WALLYCONF="+integration["configuration"], "TESTBENCH=testbench", "JOBS=3"]
    with (hardware / "build.log").open("w") as log:
        subprocess.run(cmd, env=env, check=True,stdout=log,stderr=subprocess.STDOUT)


def simulate(hardware, repo, export, label, work):
    from tools.cvw import run
    from tools.cvw.post_x5 import stage1
    work.mkdir(parents=True, exist_ok=False)
    os.environ["PATH"] = str(hardware/"bin") + os.pathsep + os.environ["PATH"]
    prepared = hardware / "overlay"
    integ = read(prepared / "integration.json")
    simulator = prepared / "sim/verilator/wkdir" / (integ["configuration"]+"_testbench") / "Vtestbench"
    checked = digest(simulator)
    software = label.removesuffix("-repeat")
    hw = "X4" if software == "X4" else "X3"
    reference = read(repo / f"results/experiments/post-x5/stage-1/receipts/{hw}/run.json")
    require(integ["config_sha256"] == reference["integration"]["config_sha256"], "configuration changed")
    inputs = work / "inputs"
    inputs.mkdir()
    for f in (f"{software}.elf", "expected-output.bin"):
        shutil.copyfile(export/ software/f, inputs/f)
    overlay = work/"overlay"
    shutil.copytree(prepared, overlay, symlinks=True)
    contract = export/"d1_contract.json"
    output = work/"runs"
    run.run(SimpleNamespace(configuration=software, contract=contract, inputs=inputs, output=output, wally=overlay,
            jobs=3, timeout=14400, max_cycles=50000000000, expected_simulator_sha256=checked,
            profile_events=True, profile_units=export/software/"units.txt"))
    expected = read(export/"capture_verification.json")[software]["custom_mnemonics"]
    events = read(output/"events.json")
    raw = read(output/"run.json")
    require(events["geometry"] == stage1.GEOMETRY and raw["status"]=="PASS", "simulation gate")
    stage1.check_events(events["total"])
    observed = {k:events["total"][k] for k in (*LOADS,*STORES,"xqmac8","xrequant","xdwmac8")}
    for k,v in expected.items():
        if k.startswith("xdwget") or k.startswith("xdwset"):
            # The X3 monitor rejects all committed bank encodings. The X4 runner separately verifies all nine forms.
            observed[k]=int(raw["metrics"]["custom_instructions"].get(k,0))
        require(observed[k] == v, f"{software} dynamic opcode mismatch: {k}")
    require(raw["output_bytes_compared"]==1000 and raw["output_sha256"]==reference["output_sha256"], "output")
    units = read(export/software/"units.json")
    require(len(units)==len(events["units"])==64 and all(
            row["instructions"]==unit["spike_instructions"] for row,unit in zip(events["units"],units)), "operator counts")
    if software in ("X3","X4"):
        original = read(repo / f"results/experiments/post-x5/stage-1/receipts/{hw}/events.json")
        require({k:events["total"][k] for k in original["total"]} == original["total"], "historical counters differ")
    write(work/"verification.json",dict(status="PASS",simulation=label, hardware=hw, simulator_sha256=checked,
          original_simulator_sha256=reference["simulator_sha256"], diagnostic_integration_sha256=digest(overlay/"integration.json"),
          exact_spike_retirements=expected, exact_rtl_retirements=observed, cycles=events["total"]["cycles"],
          instructions=events["total"]["instructions"], original_event_sha256=reference["events_sha256"],
          verified_operators=len(units), output_sha256=raw["output_sha256"]))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("hardware",type=Path)
    p.add_argument("archive_repo",type=Path)
    p.add_argument("checkpoint")
    p.add_argument("--export",type=Path)
    p.add_argument("--work",type=Path)
    a=p.parse_args()
    h=a.hardware.resolve()
    sys.path.insert(0,str(h))
    if a.work:
        simulate(h,a.archive_repo.resolve(),a.export.resolve(),a.checkpoint,a.work.resolve())
    else:
        prepare(h,a.archive_repo.resolve(),a.checkpoint)
