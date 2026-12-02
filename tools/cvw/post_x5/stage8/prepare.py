"""Prepare isolated, byte-verified DC inputs from the archived mapped-core cohort."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

from tools import nthu_synth as dc
from tools.cvw.post_x5.stage2 import Geometry, rewrite_config
from tools.cvw.prepare import WALLY_REVISION

ROOT = dc.ROOT
BUILD = ROOT / "build/experiments/post-x5/stage-8"
RESULTS = ROOT / "results/experiments/post-x5/stage-8"
JOBS = {"X4": "20261119T003058Z-126ad3376ab5", "B0": "20261117T024602Z-de7378a9bd08"}


def read(path):
    return json.loads(path.read_text())


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
    tmp.replace(path)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def prepare(archive, hardware, kib):
    geo = Geometry(kib, 4, 64)
    job = JOBS[hardware]
    base = Path("build/cvw/cad") / hardware
    retained = ROOT / "results/synthesis" / ("baseline" if hardware == "B0" else "x4") / "summary.json"
    accepted = read(retained)
    historical = archive / "synth/results" / job / "manifest.json"
    require(digest(historical.read_bytes()) == accepted["evidence_sha256"]["manifest.json"] and
            accepted["accepted_measurement"] and accepted["job_id"] == job, "archived job mismatch")
    frozen = read(historical)
    config = dict(frozen["config"])
    config.pop("resume", None)
    require(config["expected_wally_revision"] == WALLY_REVISION, "unpinned source")
    label = hardware + "-" + geo.label
    out = BUILD / "inputs" / label
    prepared, hashes = {}, {}
    for key in ("sources", "headers", "constraints", "include_dirs"):
        targets = []
        for old in config[key]:
            name = Path(old).relative_to(base)
            destination = out / name
            targets.append(destination.relative_to(ROOT).as_posix())
            if key == "include_dirs":
                continue
            data = (archive / old).read_bytes()
            require(digest(data) == frozen["files"]["inputs/" + old]["sha256"], "wrong frozen bytes " + old)
            if name.as_posix() == "synthDC/config.vh":
                data = rewrite_config(data.decode(), geo).encode()
                require("localparam logic USE_SRAM = 0;" in data.decode(), "wrong array mapping")
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(data)
            hashes[str(name)] = digest(data)
            if key == "sources":
                require(not ({"testbench", "uncore", "rvvi"} & set(name.parts)) and
                        name.name != "wallypipelinedsoc.sv", "simulation source in CAD scope")
        prepared[key] = targets
    config.update(prepared)
    config["scope"] = config["scope"].replace("16KiB D-cache", f"{kib}KiB D-cache")
    config["configuration_sha256"] = hashes["synthDC/config.vh"]
    config["name"] = "stage8-" + label
    config["configuration_provenance"] = "Archived " + job + " with Stage 2 geometry " + geo.label
    if hardware == "X4":
        sim = ROOT / "results/experiments/post-x5/stage-2/receipts" / ("X5-" + geo.label) / "runs/run.json"
        receipt = read(sim)
        integration = receipt["integration"]
        require(receipt["status"] == "PASS" and integration["wally_revision"] == WALLY_REVISION and
                integration["stage2_geometry"] == geo.describe() and
                integration["config_sha256"] == config["configuration_sha256"], "Stage 2 geometry mismatch")
        for name, expected in integration["files_sha256"].items():
            if name.startswith(("src/", "config/shared/")):
                require(hashes[name] == expected, "Stage 2 RTL mismatch: " + name)
    else:
        sim = ROOT / "results/cvw/baseline/summary.json"
        integration = read(sim)["runs"]["B0"]["integration"]
        require(integration["config_sha256"] == config["configuration_sha256"] and kib == 16,
                "B0 configuration mismatch")
    setup = dc.comparison_setup(config, dc.load_site(), dc.package(config, dc.load_site()))
    require(setup == frozen["setup"] | {"scope": config["scope"]}, "constraint, professor script or flow mismatch")
    identity = digest(json.dumps(hashes, sort_keys=True).encode())
    proof = {"hardware": hardware, "dcache_kib": kib, "geometry": geo.describe(),
             "source_sha256": hashes, "hardware_sha256": identity, "setup": setup,
             "accepted_base_job": job, "base_manifest_sha256": digest(historical.read_bytes()),
             "simulation_receipt": str(sim.relative_to(ROOT)), "simulation_receipt_sha256": digest(sim.read_bytes()),
             "configuration_sha256": config["configuration_sha256"], "wally_revision": WALLY_REVISION}
    save(RESULTS / "inputs" / (label + ".json"), proof)
    periods = (25, 22.5, 20) if kib in (16, 64) else (25,)
    for period in periods:
        config["clock"] = dict(config["clock"], period_ns=period)
        save(BUILD / "configs" / f"{label}-{period}ns.json", config)
    return label, identity


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", required=True, type=Path)
    args = cli.parse_args()
    revision = subprocess.check_output(["git", "-C", ROOT / ".deps/cvw", "rev-parse", "HEAD"], text=True).strip()
    require(revision == WALLY_REVISION, "pinned Wally checkout missing")
    for hardware, kib in (("X4", 8), ("X4", 64), ("X4", 32), ("X4", 16), ("B0", 16)):
        print(*prepare(args.archive.resolve(), hardware, kib))
