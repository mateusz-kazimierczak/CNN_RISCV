"""Independently reload a completed final DDC using the verified X4 review scripts."""
import math
import re

from tools import nthu_synth as dc
from .prepare import JOBS, RESULTS, ROOT, digest, read, require, save

REVIEW = "diagnostics/stage8-reload-a01"
ARCHIVE_SCRIPTS = "diagnostics/review/scripts"


def commands(path):
    return [line.strip() for line in path.read_text().splitlines()
            if line.strip() and not line.lstrip().startswith("#")]


def scripts(archive):
    summary = read(ROOT / "results/synthesis/x4/summary.json")
    files = {}
    for name in ("environment.csh", "run_dc.tcl"):
        path = f"{ARCHIVE_SCRIPTS}/{name}"
        data = (archive / "synth/results" / JOBS["X4"] / path).read_bytes()
        require(digest(data) == summary["evidence_sha256"][path], "wrong checkpoint review script")
        files["scripts/" + name] = data
    return dc.archive(files)


def final_checkpoint(summary):
    item = summary["checkpoints"]["20-final"]
    require(item["path"] == "checkpoints/20-final.ddc" and item["bytes"] > 0 and
            re.fullmatch(r"[0-9a-f]{64}", item["sha256"]), "invalid final checkpoint record")
    return item["sha256"]


def review(job, archive, label):
    ssh = dc.job_ssh(job)
    local = dc.RESULTS / job
    summary = read(local / "summary.json")
    expected = final_checkpoint(summary)
    entry = f"set -eu; umask 077; cd {ssh.job_path(job)}; . scripts/home_guard.sh; "
    exists = ssh.call(entry + f'test -d {REVIEW}', check=False)
    if exists.returncode == 1:
        # The mkdir claims the attempt permanently. Network ambiguity must only
        # re-inspect this directory. The shared lock spans all licensed processes.
        command = entry + f"""
test "$(cat status/state)" = SUCCEEDED
mkdir -p diagnostics
mkdir {REVIEW}
cd {REVIEW}
mkdir -p logs cache/alib tmp
tar xzf -
sha256sum ../../checkpoints/20-final.ddc > before.sha256
test "$(cut -d' ' -f1 before.sha256)" = {expected}
mkdir ../../../.active
owner="$(pwd -P)"
printf '%s\\n' "$owner" > ../../../.active/owner
finish() {{
    rc=$?
    trap - 0
    printf '%s\\n' "$rc" > exit.tmp && mv exit.tmp exit_code
    if [ "$(cat ../../../.active/owner)" = "$owner" ]; then
        rm ../../../.active/owner && rmdir ../../../.active
    fi
    exit "$rc"
}}
trap finish 0
trap 'exit 143' 15
trap 'exit 130' 2
. ../../scripts/limits.sh
timeout 3600 nice -n 10 /usr/bin/tcsh -f scripts/environment.csh > dc.log 2>&1
sha256sum -c before.sha256 > after.log
grep -qx REVIEW_COMPLETE dc.log
"""
        ssh.call(command, data=scripts(archive), timeout=3700)
    else:
        require(exists.returncode == 0, "unable to inspect review directory")
    raw = ssh.call(entry + f"cd {REVIEW}; test -f exit_code; "
                   "tar czf - exit_code before.sha256 after.log dc.log logs scripts area_hierarchy.rpt "
                   "check_design.rpt check_timing.rpt constraints.rpt constraints_all.rpt "
                   "qor.rpt timing_max.rpt reloaded.sdc", timeout=120).stdout
    target = local / REVIEW
    target.mkdir(parents=True, exist_ok=True)
    dc.safe_extract(raw, target)
    require((target / "exit_code").read_text().strip() == "0" and
            (target / "before.sha256").read_text().split()[0] == expected and
            "20-final.ddc: OK" in (target / "after.log").read_text(), "reload checkpoint integrity")
    trace = (target / "dc.log").read_text(errors="replace")
    require("REVIEW_COMPLETE" in trace.splitlines() and not re.search(r"^Error:|^REVIEW_FATAL", trace, re.M),
            "independent checkpoint check failed")
    require(commands(target / "reloaded.sdc") == commands(local / "outputs/mapped.sdc"), "SDC changed on reload")
    area = re.search(r"Total cell area:\s*([\d.]+)", (target / "area_hierarchy.rpt").read_text())
    timing = re.search(r"slack\s*\(MET\)\s*([\d.eE+-]+)", (target / "timing_max.rpt").read_text())
    require(area and timing and math.isclose(float(area[1]), summary["area"], rel_tol=0, abs_tol=0.00001)
            and math.isclose(float(timing[1]), summary["slack_ns"], rel_tol=0, abs_tol=0.0001),
            "reloaded area or setup slack differs")
    require("(VIOLATED)" not in (target / "constraints.rpt").read_text(), "reload closure violation")
    save(RESULTS / "receipts" / (label + ".json"), {
        "status": "PASS", "job_id": job, "area": float(area[1]), "slack_ns": float(timing[1]),
        "final_ddc_sha256": expected, "sdc_command_count": len(commands(target / "reloaded.sdc")),
        "files_sha256": {str(p.relative_to(local)): digest(p.read_bytes())
                         for p in sorted(target.rglob("*")) if p.is_file()},
        "fetched_summary_sha256": digest((local / "summary.json").read_bytes()),
        "input_manifest_sha256": digest((local / "manifest.json").read_bytes())})
