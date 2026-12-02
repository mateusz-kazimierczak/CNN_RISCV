"""Bind the scheduled zero-delay cache bridge to both source controls and its repeat."""

from .prepare import RESULTS, digest, read, require, save


def verify(receipt, cross, stage5, stage6, kib):
    proof = stage5["all_cells"][f"mixed-{kib}"]
    hardware_receipt = cross.parents[2] / proof["receipt"]
    # Stages are referenced from the root of the integration checkout.
    hardware = read(hardware_receipt)
    software_receipt = cross / "stage-6/full-rtl/layer-a01/runs/run.json"
    software = read(software_receipt)
    geo = read(RESULTS / "inputs" / f"X4-d{kib}k-w4-l64.json")
    expected = stage6["checkpoint"]
    first = receipt.parent.parent
    rows = []

    def verify_attempt(attempt):
        p = attempt / "runs"
        r = read(p / "run.json")
        v = read(attempt / "validation.json")
        require(
            v == read(attempt / "status.json") and v["status"] == r["status"] == "PASS",
            "unsealed zero bridge",
        )
        require(
            v["geometry_run_sha256"]
            == digest(hardware_receipt.read_bytes())
            == proof["receipt_sha256"]
            and v["scheduled_run_sha256"] == digest(software_receipt.read_bytes())
            and v["config_sha256"] == geo["configuration_sha256"]
            and r["integration"] == hardware["integration"],
            "bridge source control mismatch",
        )
        for f in ("capture.json", "contract.json", "units.json", "units.txt"):
            require(
                digest((attempt / "inputs" / f).read_bytes())
                == stage6["bridge_files"][f],
                "bridge inputs changed",
            )
        events = read(p / "events.json")
        units = read(attempt / "inputs/units.json")
        require(
            len(units) == len(events["units"]) == 64
            and events["geometry"] == geo["geometry"]["elaborated"]
            and all(
                e["instructions"] == u["instructions"]
                for e, u in zip(events["units"], units, strict=True)
            ),
            "changed operator boundaries, expected retirements or geometry",
        )
        require(
            digest((p / "output.bin").read_bytes()) == stage6["canonical_output_sha256"]
            and r["output_bytes_compared"] == 1000
            and v["events_sha256"] == digest((p / "events.json").read_bytes())
            and v["elf_sha256"] == r["elf_sha256"] == expected["elf_sha256"]
            and v["simulator_sha256"]
            == r["simulator_sha256"]
            == hardware["simulator_sha256"]
            and v["capture_id"] == expected["capture_id"]
            and r["metrics"]["scope"] == software["metrics"]["scope"]
            and r["metrics"]["custom_instructions"] == expected["custom_instructions"]
            and v["instructions"]
            == events["total"]["instructions"]
            == int(expected["expected_instructions"])
            and v["cycles"] == events["total"]["cycles"] == int(r["metrics"]["cycles"]),
            "incorrect bridge result",
        )
        return {
            "attempt": attempt.name,
            "run_sha256": digest((p / "run.json").read_bytes()),
            "validation_sha256": digest((attempt / "validation.json").read_bytes()),
            "events_sha256": v["events_sha256"],
            "cycles": v["cycles"],
            "instructions": v["instructions"],
            "simulator_sha256": v["simulator_sha256"],
        }

    rows.append(verify_attempt(first))
    for file in sorted(first.parent.glob(f"layer-{kib}-*repeat*/validation.json")):
        attempt = file.parent
        require(attempt != first, "duplicate repeat")
        rows.append(verify_attempt(attempt))
        for name in (
            "events.json",
            "metrics.json",
            "custom-metrics.json",
            "bank-metrics.json",
            "output.bin",
        ):
            require(
                (first / "runs" / name).read_bytes()
                == (attempt / "runs" / name).read_bytes(),
                "bridge repeat differs: " + name,
            )
        require(
            rows[-1]["run_sha256"] != rows[0]["run_sha256"],
            "same attempt recycled as repeat",
        )
    seal = {
        "status": "PASS" if len(rows) > 1 else "PENDING_REPEAT",
        "software": "scheduled mixed",
        "dcache_kib": kib,
        "zero_added_latency": True,
        "cad_hardware_sha256": geo["hardware_sha256"],
        "same_elf_sha256": expected["elf_sha256"],
        "source_scheduled_control_sha256": digest(software_receipt.read_bytes()),
        "source_geometry_control_sha256": proof["receipt_sha256"],
        "attempts": rows,
    }
    save(RESULTS / "receipts" / f"scheduled-{kib}k-bridge.json", seal)
    return seal
