"""Run one isolated full ELF with the qualified native RAM latency configured in its simulator."""

import argparse
import re
import shutil
from pathlib import Path
import sys
from types import SimpleNamespace
from build import A1, S1, S2, S4, digest, read, require, save

INPUT_SHA = "656c4935ee43649bf2d57b7b82e4394ea1c9a528b6c0c63148b8c787362d976b"
OUTPUT_SHA = "6df1afb3691f347c05e8e671989c0c2121a6a295ec52a38b11c1422db03e070e"


def execute(
    project, policy, cap, delay, attempt_id, proofs, bridge=None, qualified_project=None
):
    qualified_project = qualified_project or project
    core = "B1" if policy == "B1" else "X5"
    name = f"{core}-k{cap}-l{delay}"
    build_dir = qualified_project / "builds" / name
    proof = read(proofs / name / "qualification.json")
    info = read(build_dir / "build.json")
    require(
        proof["status"] == "PASS" and proof["hardware"] == info,
        "unqualified latency or build",
    )
    if delay:
        for n in [0, 5, 10, 20]:
            q = read(proofs / f"{core}-k{cap}-l{n}" / "qualification.json")
            require(q["status"] == "PASS", "incomplete fixture cohort")
        zero = read(
            qualified_project / "attempts" / "mixed-k16-l0-a01" / "validation.json"
        )
        require(
            zero["status"] == "PASS" and zero["historical_complete_events_exact"],
            "zero baseline proof",
        )
    # Bind runner/project generator hashes to the corresponding original overlay.
    old = S1 if cap == 16 else S2
    sys.path.insert(0, str(old))
    from tools.cvw import run
    from tools.cvw.post_x5 import stage1

    root = project / "attempts" / attempt_id
    root.mkdir(parents=True, exist_ok=False)
    save(
        root / "status.json",
        dict(
            status="RUNNING",
            policy=policy,
            capacity_kib=cap,
            delay=delay,
            hardware=name,
        ),
    )
    try:
        inputs = root / "inputs"
        if bridge or policy == "mixed":
            source = bridge or S4 / "inputs/mixed"
            shutil.copytree(source, inputs)
            contract = inputs / "contract.json"
        else:
            inputs.mkdir()
            for f in [core + ".elf", "expected-output.bin"]:
                shutil.copyfile(A1 / "inputs" / core / f, inputs / f)
            for f in (project / "units" / core).iterdir():
                shutil.copyfile(f, inputs / f.name)
            contract = inputs / "contract.json"
            shutil.copyfile(
                S1
                / "tools/cvw"
                / ("workloads.json" if core == "B1" else "x5_workloads.json"),
                contract,
            )
        audit = read(inputs / "capture.json")
        workload = read(contract)[core]
        require(
            audit["input_sha256"] == INPUT_SHA
            and read(contract)["expected_output_sha256"] == OUTPUT_SHA
            and digest(inputs / "units.txt") == audit["unit_map_sha256"]
            and digest(inputs / "units.json") == audit["metadata_sha256"],
            "input, oracle or Spike map changed",
        )
        require(
            workload["elf_sha256"] == digest(inputs / (core + ".elf")), "ELF changed"
        )
        if bridge or policy == "mixed":
            require(workload["capture_id"] == audit["capture_id"], "wrong capture")
        else:
            require(
                audit["elf_sha256"] == workload["elf_sha256"]
                and digest(contract) == audit["contract_sha256"],
                "historical identity",
            )
        overlay = root / "overlay"
        shutil.copytree(build_dir / "overlay", overlay, symlinks=True)
        require(
            digest(overlay / "integration.json") == info["integration_sha256"],
            "overlay changed",
        )
        run.run(
            SimpleNamespace(
                configuration=core,
                contract=contract,
                inputs=inputs,
                output=root / "runs",
                wally=overlay,
                jobs=4,
                timeout=43200,
                max_cycles=50000000000,
                expected_simulator_sha256=info["simulator_sha256"],
                profile_events=True,
                profile_units=inputs / "units.txt",
            )
        )
        rec = read(root / "runs/run.json")
        payload = read(root / "runs/events.json")
        row = payload["total"]
        require(
            rec["status"] == "PASS"
            and rec["output_bytes_compared"] == 1000
            and rec["output_sha256"] == OUTPUT_SHA,
            "RTL oracle",
        )
        geom = stage1.GEOMETRY | {"d_sets": cap * 1024 // 256, "ram_latency": delay}
        require(payload["geometry"] == geom, "elaborated geometry")
        stage1.check_events(row)
        units = read(inputs / "units.json")
        require(
            len(units) == len(payload["units"]) == 64
            and all(
                u["instructions"] == r["instructions"]
                for u, r in zip(units, payload["units"])
            ),
            "Spike per-unit retirements",
        )
        for r in payload["units"]:
            require(
                sum(r[k] for k in stage1.PARTITION) == r["cycles"]
                and r["retire_busy"] == r["instructions"]
                and r["ifu_lsu_overlap"] <= min(r["ifu_wait"], r["lsu_wait"]),
                "unit partition or overlap",
            )
        require(
            all(sum(r[k] for r in payload["units"]) <= n for k, n in row.items()),
            "summed unit totals",
        )
        for key in ["xqmac8", "xrequant", "xdwmac8"]:
            require(
                row[key] == int(workload.get("custom_instructions", {}).get(key, 0)),
                f"custom form {key}",
            )
        prior = None
        if not bridge and cap == 16 and delay == 0:
            prior = (
                S4 / "attempts/mixed-wsl-a01/runs"
                if policy == "mixed"
                else A1 / "runs" / core
            ) / "events.json"
            old_payload = read(prior)
            require(
                payload["geometry"] == old_payload["geometry"]
                and row == old_payload["total"],
                "historical full events",
            )
            if core != "B1":
                require(
                    payload == old_payload
                    and digest(root / "runs/events.json") == digest(prior),
                    "historical complete event record",
                )
        log = (root / "runs/simulation.log").read_text()
        mt = re.findall(
            r"STAGE7 RAM wait_edges=(\d+) committed_write_strobe_bytes=(\d+)", log
        )
        require(len(mt) == 1, "timing observer output")
        waits, wbytes = map(int, mt[0])
        require(
            wbytes == row["ahb_write_bytes"]
            and row["uncached_i_address_beats"] == row["uncached_d_address_beats"] == 0,
            "full-width cached traffic mismatch",
        )
        summary = dict(
            status="PASS",
            attempt=attempt_id,
            policy=policy,
            core=core,
            delay=delay,
            capacity_kib=cap,
            simulator_sha256=info["simulator_sha256"],
            config_sha256=rec["integration"]["config_sha256"],
            elf_sha256=rec["elf_sha256"],
            contract_sha256=digest(contract),
            unit_map_sha256=digest(inputs / "units.txt"),
            capture_id=audit["capture_id"],
            geometry=geom,
            events_sha256=rec["events_sha256"],
            cycles=row["cycles"],
            instructions=row["instructions"],
            output_sha256=rec["output_sha256"],
            ram_wait_edges=waits,
            write_strobe_bytes=wbytes,
            matched_units=64,
            historical_complete_events_exact=bool(prior and core != "B1"),
            historical_total_events_exact=bool(prior),
            historical_events_sha256=digest(prior) if prior else None,
        )
        save(root / "validation.json", summary)
        save(root / "status.json", summary)
    except Exception as exc:
        save(
            root / "status.json",
            dict(status="FAIL", attempt=attempt_id, error=str(exc)),
        )
        raise


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("project", type=Path)
    p.add_argument("policy")
    p.add_argument("capacity", type=int, choices=(8, 16, 32, 64))
    p.add_argument("delay", type=int, choices=(0, 5, 10, 20))
    p.add_argument("attempt")
    p.add_argument("proofs", type=Path)
    p.add_argument("--bridge", type=Path)
    p.add_argument(
        "--qualified-project",
        type=Path,
        help="Read-only hardware, fixture and original zero-latency proof namespace",
    )
    a = p.parse_args()
    execute(
        a.project,
        a.policy,
        a.capacity,
        a.delay,
        a.attempt,
        a.proofs,
        a.bridge,
        a.qualified_project,
    )
