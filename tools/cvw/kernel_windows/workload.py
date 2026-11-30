"""Build baseline-input replays from the accepted production snapshots."""
import json
from pathlib import Path
import sys

from build_soc import ROOT, WORK
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
from compiler.build_evidence import digest, verify_snapshot
from compiler.replay import make_fixtures
from tools.investigation.build import build_replay, prepare_sources

def prepare(stage):
    progression = json.loads((ROOT / "results/profiling/hardware-progression/validation.json").read_text())
    ids = {row["stage"]: row["capture_id"] for row in progression["captures"]}
    ids.update(X1=ids["X1.4"], X2=ids["X2.3"])
    capture = ROOT / "build/profiling/compiler" / ids[stage]
    manifest = capture / "manifest.json"
    if digest(manifest) != ids[stage]:
        raise ValueError("capture identity mismatch")
    snapshot = capture / "build_evidence/manifest.json"
    evidence = verify_snapshot(snapshot, json.loads(manifest.read_text())["build_evidence_sha256"])
    oracle = ROOT / "build/compiler/oracle"
    oracle = oracle / Path(json.loads((oracle / "latest.json").read_text())["capture"]).name
    workload, pack = make_fixtures(snapshot, evidence, oracle,
                                  ROOT / "tests/compiler/fixtures/oracle-golden.json",
                                  [4, 8], ["baseline"])
    # Run the same two reduction lengths in the same order on all three cores.
    if stage != "B1":
        workload["fixtures"] = [f for f in workload["fixtures"] if not f["id"].startswith("scalar_dot/")]
    work = WORK / stage / "replay"
    work.mkdir(parents=True, exist_ok=True)
    prepare_sources(work, snapshot, evidence, workload, pack)
    build_replay(work, evidence, "rv64")

if __name__ == "__main__":
    prepare(sys.argv[1])
