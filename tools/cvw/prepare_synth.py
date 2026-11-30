#!/usr/bin/env python3
"""Freeze measured B0/X1/X2/X3/X4 RTL and prepare professor CAD workspaces."""
import argparse
import hashlib
import importlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.cvw.prepare import WALLY_REVISION as PIN
from tools.cvw.professor_workspace import install_professor_flow

STAGES = {
    "B0": (None, "arch_project_rv64imc", "results/cvw/baseline/summary.json"),
    "X1": ("xqmac8", "arch_project_xqmac8", "results/cvw/full-custom/summary.json"),
    "X2": ("xrequant", "arch_project_xrequant", "results/cvw/full-custom/summary.json"),
    "X3": ("xpostinc", "arch_project_xpostinc", "results/cvw/full-postinc/summary.json"),
    "X4": ("xdwmac8", "arch_project_xdwmac8", "results/cvw/full-dwmac/summary.json"),
}
SCOPE = "wallypipelinedcore with 16KiB I-cache and 16KiB D-cache, USE_SRAM=0; external AHB boundary"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parameters(text):
    return dict(re.findall(r"\blocalparam\b[^;]*?\b(\w+)\s*=\s*([^;]+);", text))


def prepare(period, stage="B0"):
    source = ROOT / ".deps/cvw"
    revision = subprocess.check_output(["git", "-C", str(source), "rev-parse", "HEAD"], text=True).strip()
    if revision != PIN or subprocess.check_output(["git", "-C", str(source), "diff", "HEAD", "--"]):
        raise ValueError(f"requires clean pinned Wally {PIN}")
    extension, name, evidence_path = STAGES[stage]
    overlay = ROOT / "build/cvw/cad-overlays" / stage
    module = importlib.import_module("tools.cvw.prepare" + ("_" + extension if extension else ""))
    module.prepare(source, overlay)
    config = overlay / "config" / name / "config.vh"
    evidence = json.loads((ROOT / evidence_path).read_text())["runs"][stage]["integration"]
    if evidence["wally_revision"] != PIN or evidence["config_sha256"] != digest(config):
        raise ValueError(f"{stage} configuration differs from the measured RTL")
    for path, expected in evidence.get("files_sha256", {}).items():
        if path.startswith(("src/", "config/shared/")) and digest(overlay / path) != expected:
            raise ValueError(f"{stage} measured synthesizable source differs: {path}")
    baseline = ROOT / "build/cvw/cad-overlays/B0/config/arch_project_rv64imc/config.vh"
    if stage != "B0":
        if not baseline.exists():
            prepare(period, "B0")
        if parameters(config.read_text()) != parameters(baseline.read_text()):
            raise ValueError(f"{stage} changes base ISA/cache parameters outside the extension enables")

    output = ROOT / "build/cvw/cad" / stage
    output.mkdir(parents=True, exist_ok=True)
    # Enumerate upstream plus owned extension files explicitly: Path.rglob does
    # not descend all symlink directories in the non-destructive RTL overlays.
    inventory = {p.relative_to(source) for p in (source / "src").rglob("*.sv")}
    for unit in ("xqmac8", "xrequant", "xdwmac8"):
        relative = Path(f"src/ieu/{unit}.sv")
        if (overlay / relative).is_file():
            inventory.add(relative)
    inventory = sorted(p for p in inventory if p.parts[1] not in {"uncore", "rvvi"}
                       and p.name != "wallypipelinedsoc.sv")
    originals = {}
    for relative in inventory:
        target = output / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(overlay / relative, target)
        originals[str(relative)] = digest(target)
    headers = [Path("config") / name / "config.vh"]
    headers += [p.relative_to(overlay) for p in sorted((overlay / "config/shared").glob("*.vh"))]
    for relative in headers:
        target = output / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(overlay / relative, target)
        originals[str(relative)] = digest(target)
    install_professor_flow(output, name, period)
    # Explicit UTF-8 handling follows the professor's wrapperGen instructions.
    subprocess.run([sys.executable, str(output / "synthDC/scripts/wrapperGen.py"),
                    "wallypipelinedcore", str(output / "synthDC")],
                   env={**os.environ, "WALLY": str(output)}, check=True)
    shutil.copyfile(config, output / "synthDC/config.vh")
    relative = lambda p: p.relative_to(ROOT).as_posix()
    ordered = [Path("src/cvw.sv")] + [p for p in inventory if p != Path("src/cvw.sv")]
    manifest = {
        "name": "cv-wally-" + stage.lower(), "kind": "core", "scope": SCOPE,
        "stage": stage, "hardware_aliases": ["A0", "B0", "B1"] if stage == "B0" else (["X4", "X5"] if stage == "X4" else [stage]),
        "expected_wally_revision": PIN, "configuration_sha256": digest(config),
        "configuration_provenance": "Exact header and modified synthesizable RTL hashes match " + evidence_path,
        "memory_implementation": "Standard-cell mapping of unchanged USE_SRAM=0 arrays; no SRAM macros or blackboxes",
        "top": "wallypipelinedcorewrapper",
        "sources": [relative(output / p) for p in ordered] + [relative(output / "synthDC/wallypipelinedcorewrapper.sv")],
        "headers": [relative(output / "synthDC/config.vh")] + [relative(output / p) for p in headers if "shared" in p.parts],
        "include_dirs": [relative(output / "synthDC"), relative(output / "config/shared")],
        "defines": [], "parameters": {}, "maxopt": 0, "reset_false_path": True,
        "clock": {"port": "clk", "period_ns": period, "uncertainty_ns": 0.1},
        "reset": "reset", "input_delay_ns": 1.0, "output_delay_ns": 1.0,
        "constraints": [], "allowed_blackboxes": []
    }
    (output / "source-identity.json").write_text(json.dumps({
        "stage": stage, "wally_revision": PIN, "measured_evidence": evidence_path,
        "configuration_sha256": digest(config), "files_sha256": originals,
    }, indent=2, sort_keys=True) + "\n")
    path = ROOT / "synth/configs" / ("cv_wally_" + stage.lower() + ".json")
    path.write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"{stage}: {len(manifest['sources'])} sources; measured config {digest(config)}")
    print(path)
    return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--period-ns", type=float, default=25.0,
                        help="shared optimization target, not measured Fmax (default 25 ns)")
    parser.add_argument("--stage", choices=(*STAGES, "all"), default="B0")
    args = parser.parse_args()
    if not 0 < args.period_ns < float("inf"):
        parser.error("period must be finite and positive")
    for stage in STAGES if args.stage == "all" else [args.stage]:
        prepare(args.period_ns, stage)
