"""Use Stage 1's frozen runner and simulator to execute independent Stage 3 jobs."""

import argparse
import concurrent.futures
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from types import SimpleNamespace

HARDWARE = {"X3": "X3", "D1": "X3", "D1-repeat": "X3", "X4": "X4"}
SIMS = {"X3": "2fc37b85b6f344798ca376ab86e1057c1d15d2bd5ed67aac5664ff6e6bb322db",
        "X4": "e2524bc240b5af2fa921cfd7233f44b77828b12494e0b7b317d7ec30f84e07c0"}


def read(path):
    return json.loads(path.read_text())


def write(path, obj):
    p = path.with_suffix(".tmp")
    p.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n")
    p.replace(path)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def job(project, attempt, label, recover):
    checkpoint = label.removesuffix("-repeat")
    hardware = HARDWARE[label]
    package = project / "hardware" / hardware
    sys.path.insert(0, str(package))
    from tools.cvw import run
    from tools.cvw.post_x5 import stage1
    require(run.ROOT == package, "expected the source-hash-bound historical runner")
    historical = read(package / "historical/run.json")
    exports = project / "export"
    contract = exports / "d1_contract.json"
    source = exports / checkpoint
    item = read(contract)[checkpoint]
    require(historical["status"] == "PASS" and historical["simulator_sha256"] ==
            historical["expected_simulator_sha256"] == SIMS[hardware], "historical simulator identity")
    require(item["hardware_configuration"] == hardware and historical["workload"]["extension"] == item["extension"],
            "software/hardware binding")
    source_overlay = package / "overlay"
    require(read(source_overlay / "integration.json") == historical["integration"], "historical integration identity")
    output = attempt / "runs" / label
    output.parent.mkdir(exist_ok=True)
    table = source / "units.txt"
    audit = read(exports / "capture_verification.json")[checkpoint]
    require(digest(table) == audit["operator_map_sha256"], "operator proof changed")
    if recover and checkpoint == "D1":
        previous = recover / "runs" / label
        require(read(previous / "run.json")["status"] == "PASS", "old RTL job has no passing receipt")
        shutil.copytree(previous, output)
    else:
        inputs = attempt / "inputs" / label
        inputs.mkdir(parents=True)
        for name in (f"{checkpoint}.elf", "expected-output.bin"):
            shutil.copyfile(source / name, inputs / name)
        overlay = attempt / "overlays" / label
        shutil.copytree(source_overlay, overlay, symlinks=True)
        run.run(SimpleNamespace(configuration=checkpoint, contract=contract, inputs=inputs, output=output,
                                wally=overlay, jobs=4, timeout=14400, max_cycles=50000000000,
                                expected_simulator_sha256=SIMS[hardware], profile_events=True, profile_units=table))
    receipt, events = read(output / "run.json"), read(output / "events.json")
    require(events["geometry"] == stage1.GEOMETRY and receipt["output_bytes_compared"] == 1000, "geometry/output")
    require(receipt["status"] == "PASS" and receipt["simulator_sha256"] == SIMS[hardware], "runner verification")
    require(receipt["integration"] == historical["integration"] and receipt["elf_sha256"] == item["elf_sha256"]
            and receipt["contract_sha256"] == digest(contract) and receipt["profile_units_sha256"] == digest(table)
            and receipt["events_sha256"] == digest(output / "events.json")
            and (output / "output.bin").read_bytes() == (source / "expected-output.bin").read_bytes()
            and receipt["metrics"]["custom_instructions"] == item["custom_instructions"]
            and int(receipt["metrics"]["instructions"]) == int(item["expected_instructions"]), "receipt integrity")
    stage1.check_events(events["total"])
    units = read(source / "units.json")
    require(len(events["units"]) == len(units), "execution unit count")
    for proof, row in zip(units, events["units"]):
        require(proof["spike_instructions"] == row["instructions"], "unit retired instructions")
        # An operator boundary can separate a line installation from its bus acknowledgement.
        # Reconcile bus event pairs only across the complete invocation.
        require(all(type(n) is int and 0 <= n < 2**64 for n in row.values()) and
                sum(row[k] for k in stage1.PARTITION) == row["cycles"] and
                row["retire_busy"] == row["instructions"] and row["branch_mispredicts"] <=
                min(row["branches"], row["control_mispredicts"]) and
                row["ifu_lsu_overlap"] <= min(row["ifu_wait"], row["lsu_wait"]), "per-unit conservation")
    for key, value in events["total"].items():
        require(sum(row[key] for row in events["units"]) <= value, f"overlapping unit counter {key}")
    if hardware == "X3":
        require(events["total"]["xdwmac8"] == 0 and all(audit["custom_mnemonics"][n] == 0
                for n in audit["custom_mnemonics"] if n.startswith("xdw")), "unexpected bank operation")
    if checkpoint != "D1":
        original = read(package / "historical/events.json")
        require(digest(package / "historical/events.json") == historical["events_sha256"], "historical event identity")
        require(events["total"] == original["total"] and receipt["metrics"] == historical["metrics"] and
                receipt["elf_sha256"] == historical["elf_sha256"], "stage-1 comparison mismatch")


def supervise(project, attempt, recover):
    attempt.mkdir(parents=True, exist_ok=False)
    data = dict(status="RUNNING", jobs={k:{"status":"PLANNED"} for k in HARDWARE}, pid=os.getpid(),
                start_commit="0d947879305e94d10a9d38e1b6269173d3202de6", launch_parallelism=2,
                os=list(os.uname()), simulator_sha256=SIMS)
    path = attempt / "run_manifest.json"
    if recover:
        data["recovered_d1"] = str(recover)
    write(path, data)
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        for batch in (("D1","D1-repeat"), ("X3","X4")):
            futures = {}
            for label in batch:
                cmd = [sys.executable, str(Path(__file__).resolve()), str(project), str(attempt), "--job", label]
                if recover and label.startswith("D1"):
                    cmd += ["--recover-d1", str(recover)]
                data["jobs"][label] = dict(status="RUNNING",command=cmd)
                write(path, data)
                def execute(cmd, label):
                    with (attempt / f"{label}.log").open("w") as handle:
                        return subprocess.run(cmd, stdout=handle, stderr=subprocess.STDOUT).returncode
                futures[pool.submit(execute,cmd,label)] = label
            for future in concurrent.futures.as_completed(futures):
                label = futures[future]
                data["jobs"][label]["status"] = "PASS" if future.result() == 0 else "FAIL"
                write(path, data)
            if any(data["jobs"][label]["status"] != "PASS" for label in batch):
                break
    for row in data["jobs"].values():
        if row["status"] == "PLANNED":
            row["status"] = "BLOCKED"
    data["status"] = "PARTIAL"
    if all(row["status"] == "PASS" for row in data["jobs"].values()):
        for name in ("events.json", "metrics.json", "custom-metrics.json", "output.bin"):
            require(digest(attempt / "runs/D1" / name) == digest(attempt / "runs/D1-repeat" / name),
                    f"D1 repeat differs on {name}")
        data.update(status="PASS", d1_repeat_exact=True)
    write(path, data)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("project", type=Path)
    p.add_argument("attempt", type=Path)
    p.add_argument("--job", choices=HARDWARE)
    p.add_argument("--recover-d1", type=Path, help="Reuse completed D1 RTL receipts after a collector-only failure")
    a = p.parse_args()
    if a.job:
        job(a.project.resolve(), a.attempt.resolve(), a.job, a.recover_d1)
    else:
        supervise(a.project.resolve(), a.attempt.resolve(), a.recover_d1)
