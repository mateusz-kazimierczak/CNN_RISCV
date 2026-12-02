"""Reconcile two collected Section 9 zero-delay repeats to the independent Stage 5/6 controls."""

import argparse
import hashlib
import json
from pathlib import Path


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(ok, label):
    if not ok:
        raise ValueError(label)


def main(a):
    s5 = a.stage5
    s6 = a.stage6
    mixed = s5 / "remote/attempts/mixed-64-a01/runs"
    ref = s6 / "full-rtl/layer-a01"
    r5 = read(mixed / "run.json")
    r6 = read(ref / "runs/run.json")
    sel5 = read(s5 / "selection.json")["fastest"]
    sel6 = read(s6 / "schedule_selection.json")
    map4 = read(s5.parent / "stage-4/full-rtl/policy_verification.json")["software"]["mixed"][
        "pointwise_tiles"
    ]
    require(
        map4 == sel6["tiles_by_node"]
        and len(map4) == 32
        and sel5["tile"] == "mixed"
        and sel5["capacity_kib"] == 64,
        "tile choice",
    )
    hw = read(mixed / "events.json")["geometry"]
    require(
        hw["d_sets"] == 256
        and hw["d_ways"] == 4
        and hw["d_line_bytes"] == 64
        and hw["ram_latency"] == 0,
        "geometry",
    )
    y = []
    runs = []
    for folder in [a.first] + ([a.repeat] if a.repeat else []):
        out = folder / "runs"
        v = read(folder / "validation.json")
        r = read(out / "run.json")
        ev = read(out / "events.json")
        require(
            read(folder / "status.json") == v and v["status"] == r["status"] == "PASS", "admission"
        )
        require(
            v["geometry_run_sha256"] == sha(mixed / "run.json")
            and v["scheduled_run_sha256"] == sha(ref / "runs/run.json"),
            "matched source receipts",
        )
        require(
            r["elf_sha256"] == r6["elf_sha256"] == v["elf_sha256"]
            and r["workload"] == r6["workload"]
            and r["contract_sha256"] == r6["contract_sha256"]
            and r["profile_units_sha256"] == r6["profile_units_sha256"],
            "frozen software",
        )
        for name in ["contract.json", "capture.json", "units.json", "units.txt"]:
            require(
                sha(folder / "inputs" / name) == sha(ref / "inputs" / name), "frozen export " + name
            )
        require(
            r["integration"] == r5["integration"]
            and r["simulator_sha256"] == r["expected_simulator_sha256"] == r5["simulator_sha256"]
            and ev["geometry"] == hw,
            "hardware",
        )
        require(
            r["output_bytes_compared"] == (out / "output.bin").stat().st_size == 1000
            and sha(out / "output.bin")
            == r5["output_sha256"]
            == r6["output_sha256"]
            == r["output_sha256"],
            "oracle",
        )
        logs = (out / "simulation.log").read_text()
        require(
            r6["workload"]["pass_text"] in logs
            and "Unexpected trap pc=" not in logs
            and "SUCCESS! All tests ran without failures." in logs
            and "PROJECT saved 1000 output bytes" in logs,
            "monitor success",
        )
        metric = read(out / "metrics.json")
        tot = ev["total"]
        require(
            metric["scope"] == r6["metrics"]["scope"]
            and int(metric["cycles"]) == tot["cycles"] == v["cycles"]
            and tot["instructions"] == 165948342 == int(metric["instructions"]),
            "invocation",
        )
        forms = read(out / "custom-metrics.json") | read(out / "bank-metrics.json")
        require(
            forms == r6["metrics"]["custom_instructions"] == r["workload"]["custom_instructions"]
            and all(int(forms[k]) == tot[k] for k in ("xqmac8", "xrequant", "xdwmac8")),
            "individual forms",
        )
        u = read(ref / "inputs/units.json")
        ref_units = read(ref / "runs/events.json")["units"]
        require(len(ev["units"]) == len(u) == 64, "unit coverage")
        for current, sw, old in zip(ev["units"], u, ref_units, strict=True):
            require(
                current["instructions"] == sw["instructions"]
                and all(
                    current[k] == old[k] for k in ("instructions", "xqmac8", "xrequant", "xdwmac8")
                ),
                "operator retirements",
            )
        for counts in [tot, *ev["units"]]:
            require(
                sum(c for k, c in counts.items() if k.startswith("no_retire_"))
                + counts["retire_busy"]
                == counts["cycles"]
                and counts["retire_busy"] == counts["instructions"],
                "cycle partition",
            )
        require(
            all(sum(unit[k] for unit in ev["units"]) <= n for k, n in tot.items()), "unit overlap"
        )
        require(
            tot["d_line_bus_completions"]
            == sum(
                tot[k]
                for k in ("d_read_fills", "d_write_fills", "d_unclassified_fills", "d_writebacks")
            ),
            "fills/writebacks",
        )
        require(r["events_sha256"] == sha(out / "events.json") == v["events_sha256"], "raw digest")
        y.append(tot["cycles"])
        runs.append(r["events_sha256"])
    if a.repeat:
        require(runs[0] == runs[1] and y[0] == y[1], "independent repeat")
    c = y[0]
    us = int(r5["metrics"]["cycles"])
    cs = int(r6["metrics"]["cycles"])
    return dict(
        status="PASS",
        reviewer="/root/joint_cache",
        cycles=c,
        instructions=165948342,
        events_sha256=runs[0],
        repeat_events_sha256=runs[1] if a.repeat else None,
        per_attempt_unit_windows=64,
        stage5_mixed64=us,
        stage6_scheduled16=cs,
        scheduling_savings_same_64=us - c,
        capacity_savings_same_scheduled_elf=cs - c,
        scheduling_speedup_same_64=us / c,
        capacity_speedup_same_scheduled_elf=cs / c,
        scope="Section 9.2 zero-delay full RTL and independently matched repeated event file."
        if a.repeat
        else "Section 9.2 same-geometry primary receipt only. Independent repeat is pending.",
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for field in ("stage5", "stage6", "first"):
        p.add_argument(field, type=Path)
    p.add_argument("repeat", type=Path, nargs="?")
    args = p.parse_args()
    print(json.dumps(main(args), indent=2))
