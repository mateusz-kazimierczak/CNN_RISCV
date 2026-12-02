"""Compare the tracked simulation RTL to the exact files packaged for synthesis."""

import argparse
import hashlib
import json
from pathlib import Path

from .baselines import EVIDENCE, OUTPUT, digest, read, require


def content_hash(mapping, **kwargs):
    return hashlib.sha256(
        json.dumps(mapping, sort_keys=True, **kwargs).encode()
    ).hexdigest()


def verify(cache_evidence, cad_evidence):
    baseline = read(OUTPUT / "baseline.json")
    host_path = cache_evidence / "host_identity.json"
    host = read(host_path)
    pins = {
        "cvw": baseline["wally_revision"],
        "verilator-src": baseline["verilator_revision"],
    }
    require(
        host["status"] == "PASS" and host["source_revisions"] == pins,
        "simulation source pins differ",
    )
    active_config = host["active_config"]
    reference = read(cad_evidence / "inputs/X4-d16k-w4-l64.json")
    geometries = []
    for kib in (8, 16, 32, 64):
        point = f"X4-d{kib}k-w4-l64"
        cad_path = cad_evidence / "inputs" / (point + ".json")
        cad = read(cad_path)
        geom = host["geometries"][str(kib)]
        sim_sources = dict(host["stage4_resolved_rtl_config"])
        sim_sources[active_config] = geom["config_sha256"]
        sim_digest = content_hash(sim_sources, separators=(",", ":"))
        require(
            sim_digest == geom["resolved_rtl_config_sha256"],
            point + " simulation file set",
        )
        cad_sources = cad["source_sha256"]
        require(
            content_hash(cad_sources) == cad["hardware_sha256"],
            point + " CAD input set",
        )
        require(cad["wally_revision"] == pins["cvw"], point + " CAD source revision")
        require(
            cad["hardware"] == "X4" and cad["dcache_kib"] == kib,
            point + " hardware label",
        )
        require(
            cad["setup"] == {**reference["setup"], "scope": cad["setup"]["scope"]},
            point + " CAD settings differ",
        )
        matched = sorted(sim_sources.keys() & cad_sources.keys())
        require(
            set(cad_sources) - set(matched)
            == {"synthDC/config.vh", "synthDC/wallypipelinedcorewrapper.sv"},
            point + " CAD source lacks simulation counterpart",
        )
        require(
            all(cad_sources[k] == sim_sources[k] for k in matched),
            point + " RTL bytes differ",
        )
        require(
            cad_sources["synthDC/config.vh"]
            == cad["configuration_sha256"]
            == sim_sources[active_config],
            point + " active config differs",
        )
        require(
            cad_sources["synthDC/wallypipelinedcorewrapper.sv"]
            == reference["source_sha256"]["synthDC/wallypipelinedcorewrapper.sv"],
            point + " wrapper differs",
        )
        old_run_path = EVIDENCE.parents[2] / cad["simulation_receipt"]
        require(
            digest(old_run_path) == cad["simulation_receipt_sha256"],
            point + " historical receipt differs",
        )
        old_events = read(old_run_path.with_name("events.json"))
        require(
            old_events["geometry"] == cad["geometry"]["elaborated"],
            point + " elaboration differs",
        )
        geometries.append(
            {
                "dcache_kib": kib,
                "source_header_matches": len(matched),
                "active_config_sha256": geom["config_sha256"],
                "simulation_source_set_sha256": sim_digest,
                "cad_source_set_sha256": cad["hardware_sha256"],
                "cad_inputs_json_sha256": digest(cad_path),
                "historical_receipt": cad["simulation_receipt"],
            }
        )
    return {
        "source": "X4 synthesizable core shared by X4 and X5 software",
        "method": "All CAD source and header bytes are checked against the resolved simulation sources. The active config has a different pathname in CAD. The synthesis-only top wrapper is checked against the accepted 16 KiB cohort.",
        "simulation_manifest_sha256": digest(host_path),
        "synthesis_wrapper_sha256": reference["source_sha256"][
            "synthDC/wallypipelinedcorewrapper.sv"
        ],
        "geometry_inputs": geometries,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache-evidence", type=Path, default=EVIDENCE / "stage-5")
    parser.add_argument("--cad-evidence", type=Path, default=EVIDENCE / "stage-8")
    args = parser.parse_args()
    evidence = verify(args.cache_evidence, args.cad_evidence)
    (OUTPUT / "geometry_identity.json").write_text(
        json.dumps(evidence, indent=2) + "\n"
    )
