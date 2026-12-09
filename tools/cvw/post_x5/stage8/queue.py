"""Serialize fresh DC jobs and final-DDC checks. Existing submit intents are never relaunched."""
import argparse
import contextlib
import datetime
import fcntl
import os
from pathlib import Path
import re
import subprocess
import sys
import time

from tools import nthu_synth as dc
from .prepare import BUILD, RESULTS, ROOT, digest, read, require, save
from .reload import commands, review

PRIMARY = ["X4-d8k-w4-l64-25ns", "X4-d64k-w4-l64-25ns", "X4-d32k-w4-l64-25ns"]
SWEEP = [f"{hw}-d16k-w4-l64-{period}ns" for period in (22.5, 20) for hw in ("B0", "X4")] + [
    f"X4-d64k-w4-l64-{period}ns" for period in (22.5, 20)
]


def stamp():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def check_inputs(label, smoke):
    cfg = dc.read_config(BUILD / "configs" / (label + ".json"))
    proof = read(RESULTS / "inputs" / (label.rsplit("-", 1)[0] + ".json"))
    site = dc.load_site()
    dc.policy(site)
    files = dc.package(cfg, site)
    setup = dc.comparison_setup(cfg, site, files)
    require(setup == proof["setup"] | {"clock": cfg["clock"]}, "setup changed after preparation")
    require(float(label.rsplit("-", 1)[1][:-2]) == cfg["clock"]["period_ns"] and
            cfg["clock"] == proof["setup"]["clock"] | {"period_ns": cfg["clock"]["period_ns"]}, "bad sweep clock")
    prefix = "inputs/" + str((BUILD / "inputs" / label.rsplit("-", 1)[0]).relative_to(ROOT)) + "/"
    require({name.removeprefix(prefix): digest(data) for name, data in files.items() if name.startswith("inputs/")}
            == proof["source_sha256"], "frozen geometry or source changed")
    tiny = read(dc.RESULTS / smoke / "summary.json")
    require(tiny["state"] == "SUCCEEDED" and tiny["drc_checked"] == 1 and tiny["constraint_violations"] == 0,
            "fresh smoke unqualified")
    return cfg


def find_job(log):
    if log.exists():
        ids = re.findall(r"^job_id=(\S+)$", log.read_text(), re.M)
        require(len(ids) == 1, "submit intent without a unique ID; inspect local manifests and job state")
        dc.validate_job(ids[0])
        return ids[0]


def check_serialized_constraints(label, local, archive):
    from .prepare import JOBS

    reference = commands(archive / "synth/results" / JOBS["X4"] / "outputs/mapped.sdc")
    actual = commands(local / "outputs/mapped.sdc")
    period = float(label.rsplit("-", 1)[1][:-2])
    if period == 25:
        require(actual == reference, "serialized constraints differ from historical control")
        return
    clocks = [line for line in actual if line.startswith("create_clock ")]
    actual_clock = re.search(r"-period\s+([\d.]+)", clocks[0]) if len(clocks) == 1 else None
    require(actual_clock and float(actual_clock[1]) == period
            and len(actual) == len(reference)
            and [line for line in actual if not line.startswith("create_clock ")]
            == [line for line in reference if not line.startswith("create_clock ")],
            "clock trial changed unrelated constraints or has the wrong period")


def supervise(attempt, archive, smoke, optional, *, primary=PRIMARY, sweep=SWEEP):
    attempt.mkdir(exist_ok=True, parents=True)
    state = attempt / "queue.json"
    records = read(state)["rows"] if state.exists() else {}
    def update(label, status, **other):
        records[label] = {**records.get(label, {}), "status": status, **other}
        save(state, {"updated_utc": stamp(), "smoke_job": smoke, "pid": os.getpid(), "rows": records})
    for label in (*primary, *sweep):
        if records.get(label, {}).get("status") in {"PASS", "FAIL"}:
            continue
        if label in sweep and (not optional or any(records[n]["status"] != "PASS" for n in primary)):
            update(label, "SKIPPED", reason="sweep requires enabled budget and fully qualified primary rows")
            continue
        cfg = check_inputs(label, smoke)
        log = attempt / (label + ".submit.log")
        job = find_job(log)
        if not job:
            require(dc.doctor(dc.load_site()) == 0, "fresh CAD access preflight failed")
            # Creating this file BEFORE running submit is a durable intent.
            with log.open("x") as stream:
                update(label, "SUBMIT_INTENT")
                proc = subprocess.Popen([sys.executable, "tools/nthu_synth.py", "submit", "--config",
                                         str(BUILD / "configs" / (label + ".json")), "--allow-full-core",
                                         "--smoke-job", smoke], cwd=ROOT, stdout=stream, stderr=subprocess.STDOUT)
                for _ in range(180):
                    if "job_id=" in log.read_text() or proc.poll() is not None:
                        break
                    time.sleep(1)
                job = find_job(log)
        require(read(dc.RESULTS / job / "manifest.json")["config"] == cfg, "recorded job input differs")
        ssh = dc.job_ssh(job)
        errors = 0
        while True:
            try:
                status = dc.status(ssh, job)
                errors = 0
            except (OSError, ValueError, subprocess.TimeoutExpired):
                errors += 1
                if errors > 10:
                    raise
                update(label, "REMOTE_STATUS_RETRY", job_id=job, read_attempt=errors)
                time.sleep(45)
                continue
            remote = status.get("state")
            if remote in ("SUCCEEDED", "FAILED"):
                break
            require(remote == "STAGED" or (remote == "RUNNING" and status.get("liveness") == "LIVE"),
                    f"{job} has ambiguous state {status}. Inspect before recovery")
            update(label, remote, job_id=job, liveness=status.get("liveness"))
            time.sleep(45)
        update(label, "FETCHING", job_id=job, remote_state=remote)
        local = dc.RESULTS / job
        if not (local / "summary.json").is_file():
            with (attempt / (label + ".fetch.log")).open("a") as stream, contextlib.redirect_stdout(stream):
                dc.fetch(ssh, job)
        summary = read(local / "summary.json")
        require(summary["state"] == remote, "local snapshot differs from terminal job")
        if remote == "FAILED":
            update(label, "FAIL", reason=summary["failure_reason"])
            continue
        metrics = dc.parse_reports(local)
        require(metrics["drc_checked"] == 1 and metrics["constraint_violations"] == 0 and
                metrics["slack_ns"] >= 0 and metrics["blackbox_count"] == 0, "closure gates failed")
        update(label, "RELOADING", job_id=job)
        review(job, archive, label)
        check_serialized_constraints(label, local, archive)
        update(label, "PASS", job_id=job, area=metrics["area"], slack_ns=metrics["slack_ns"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--attempt", type=Path, required=True)
    cli.add_argument("--archive", type=Path, required=True)
    cli.add_argument("--smoke-job", required=True)
    cli.add_argument("--clock-sweep", action="store_true")
    args = cli.parse_args()
    attempt = args.attempt.resolve()
    with (attempt / "queue.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            supervise(attempt, args.archive.resolve(), args.smoke_job, args.clock_sweep)
        except Exception as exc:
            save(attempt / "queue-error.json", {"at_utc": stamp(), "exception": type(exc).__name__,
                                                "message": str(exc).splitlines()[0]})
            raise
