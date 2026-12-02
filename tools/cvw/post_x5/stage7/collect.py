"""Join only independently verified same-ELF rows; choose the nominal attempt, never average repeats."""

from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
from build import digest, read, require, save
from supervisor import JOBS
from verify import OUT, verify_run

COHORTS = (("B1", 16), ("original", 16), ("mixed", 16), ("mixed", 64))
LEVELS = (0, 5, 10, 20)


def csv_file(path, rows):
    fields = list(dict.fromkeys(k for r in rows for k in r))
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def family_name(s):
    name = s.split("/")[1]
    if name.startswith("depthwise"):
        return "depthwise"
    if name.startswith("pointwise"):
        return "pointwise"
    if name.startswith("stem"):
        return "stem"
    return name


def collect():
    programs = read(OUT / "workloads.json")
    measurements = {}
    receipts = {}
    index = []
    units = []
    families = []
    sweep = []
    slopes = []
    for policy, cap, delay, attempt in JOBS:
        name = f"{policy}-k{cap}-l{delay}-{attempt}"
        path = OUT / "receipts" / name
        if not path.exists():
            index.append(dict(attempt=name, status="PENDING"))
            continue
        record, payload, sw = verify_run(path, programs)
        require(
            (
                record["policy"],
                record["core"],
                record["capacity_kib"],
                record["delay"],
                record["attempt"],
            )
            == (policy, "B1" if policy == "B1" else "X5", cap, delay, name),
            "mislabeled run",
        )
        index.append(
            dict(
                attempt=name,
                status="PASS",
                events_sha256=record["events_sha256"],
                validation_sha256=digest(path / "validation.json"),
                path=str(path.relative_to(OUT)),
            )
        )
        key = (policy, cap, delay)
        if attempt != "a01":
            prior = receipts[key]
            require(
                payload == measurements[key]
                and record["events_sha256"] == prior["events_sha256"]
                and all(
                    prior[k] == record[k]
                    for k in [
                        "simulator_sha256",
                        "elf_sha256",
                        "ram_wait_edges",
                        "write_strobe_bytes",
                        "capture_id",
                        "output_sha256",
                        "contract_sha256",
                    ]
                ),
                "repeat mismatch",
            )
            continue
        measurements[key] = payload
        receipts[key] = record
    for policy, cap in COHORTS:
        for d in LEVELS:
            key = (policy, cap, d)
            base = dict(policy=policy, dcache_kib=cap, extra_ram_wait_cycles=d)
            nominal = receipts.get(key)
            if nominal is None:
                sweep.append({**base, "status": "PENDING"})
                continue
            sw = programs[policy]
            payload = measurements[key]
            total = payload["total"]
            cycles = total["cycles"]
            zero = measurements[(policy, cap, 0)]["total"]
            c0 = zero["cycles"]
            b1 = measurements.get(("B1", 16, d))
            require(
                all(
                    total[k] == zero[k]
                    for k in ["instructions", "xqmac8", "xrequant", "xdwmac8"]
                ),
                "unstable retirements",
            )
            fills = (
                total["d_read_fills"]
                + total["d_write_fills"]
                + total["d_unclassified_fills"]
            )
            counts = sw["custom_forms"]
            row = dict(
                **base,
                status="PASS",
                attempt=nominal["attempt"],
                elf_sha256=sw["elf_sha256"],
                simulator_sha256=nominal["simulator_sha256"],
                events_sha256=nominal["events_sha256"],
                **total,
                ram_wait_edges=nominal["ram_wait_edges"],
                actual_write_strobe_bytes=nominal["write_strobe_bytes"],
                logical_macs=sw["logical_macs"],
                memory_instructions=sw["memory_instructions"],
                **{f"{k}_bytes": v for k, v in sw["footprint_bytes"].items()},
                **{k: v for k, v in counts.items() if k not in total},
                cpi=cycles / total["instructions"],
                d_fills=fills,
                d_mpki=fills * 1000 / total["instructions"],
                i_mpki=total["i_fills"] * 1000 / total["instructions"],
                same_elf_zero_cycles=c0,
                slowdown_vs_zero=cycles / c0,
                cycle_delta_vs_zero=cycles - c0,
                cycle_speedup_vs_zero=c0 / cycles,
                cycle_reduction_vs_zero=1 - cycles / c0,
                b1_same_delay_cycles=(b1["total"]["cycles"] if b1 else None),
                speedup_vs_b1_same_delay=(
                    b1["total"]["cycles"] / cycles if b1 else None
                ),
            )
            sweep.append(row)
            sums = defaultdict(Counter)
            for info, ev, prior in zip(
                sw["units"],
                payload["units"],
                measurements[(policy, cap, 0)]["units"],
                strict=True,
            ):
                family = family_name(info["implementation"])
                require(
                    ev["instructions"] == prior["instructions"],
                    "unit retirement changed with latency",
                )
                sums[family].update(ev)
                units.append(
                    dict(
                        **base,
                        symbol=info["symbol"],
                        nodes=",".join(map(str, info["nodes"])),
                        implementation=info["implementation"],
                        family=family,
                        **ev,
                        cycles_vs_zero=ev["cycles"] - prior["cycles"],
                        slowdown_vs_zero=ev["cycles"] / prior["cycles"],
                    )
                )
            residual = {
                k: v - sum(r[k] for r in sums.values()) for k, v in total.items()
            }
            sums["invocation residual"].update(residual)
            for family, data in sums.items():
                families.append(dict(**base, family=family, **data))
            if d:
                prev = LEVELS[LEVELS.index(d) - 1]
                if p := measurements.get((policy, cap, prev)):
                    diff = cycles - p["total"]["cycles"]
                    slopes.append(
                        dict(
                            policy=policy,
                            dcache_kib=cap,
                            from_delay=prev,
                            to_delay=d,
                            cycle_delta=diff,
                            cycles_per_additional_wait_cycle=diff / (d - prev),
                            delta_ram_wait_edges=nominal["ram_wait_edges"]
                            - receipts[(policy, cap, prev)]["ram_wait_edges"],
                        )
                    )
    refs = {
        (r["policy"], r["dcache_kib"], r["family"]): r["cycles"]
        for r in families
        if r["extra_ram_wait_cycles"] == 0
    }
    for r in families:
        start = refs[(r["policy"], r["dcache_kib"], r["family"])]
        r.update(
            zero_cycles=start,
            cycles_vs_zero=r["cycles"] - start,
            slowdown_vs_zero=r["cycles"] / start if start else None,
        )
    # Each contrast holds delay fixed. Only the mixed-16 versus mixed-64
    # comparison also holds the complete software image fixed.
    paired = []
    by_key = {
        (r["policy"], r["dcache_kib"], r["extra_ram_wait_cycles"]): r
        for r in sweep
        if r["status"] == "PASS"
    }
    comparisons = [
        ("fixed ELF, cache capacity", ("mixed", 16), ("mixed", 64)),
        ("fixed hardware, tile policy", ("original", 16), ("mixed", 16)),
        ("scalar versus X5 at 16 KiB", ("B1", 16), ("original", 16)),
        ("scalar versus mixed at 16 KiB", ("B1", 16), ("mixed", 16)),
        ("scalar versus mixed, capacity also changes", ("B1", 16), ("mixed", 64)),
    ]
    for label, reference, candidate in comparisons:
        for d in LEVELS:
            a, b = by_key.get((*reference, d)), by_key.get((*candidate, d))
            if not (a and b):
                continue
            paired.append(
                dict(
                    comparison=label,
                    extra_ram_wait_cycles=d,
                    reference_policy=reference[0],
                    reference_dcache_kib=reference[1],
                    candidate_policy=candidate[0],
                    candidate_dcache_kib=candidate[1],
                    reference_cycles=a["cycles"],
                    candidate_cycles=b["cycles"],
                    cycles_saved=a["cycles"] - b["cycles"],
                    cycle_speedup=a["cycles"] / b["cycles"],
                    cycle_reduction=1 - b["cycles"] / a["cycles"],
                    delta_d_fills=b["d_fills"] - a["d_fills"],
                    delta_nominal_ahb_bytes=b["ahb_write_bytes"]
                    + b["ahb_read_bytes"]
                    - a["ahb_write_bytes"]
                    - a["ahb_read_bytes"],
                    delta_ram_wait_edges=b["ram_wait_edges"] - a["ram_wait_edges"],
                    reference_events_sha256=a["events_sha256"],
                    candidate_events_sha256=b["events_sha256"],
                )
            )
    for file, rows in [
        ("memory_latency_sweep", sweep),
        ("memory_latency_operators", units),
        ("memory_latency_families", families),
        ("finite_differences", slopes),
        ("matched_contrasts", paired),
    ]:
        csv_file(OUT / (file + ".csv"), rows)
    save(
        OUT / "run_index.json",
        dict(
            status=(
                "PASS"
                if len(measurements) == 16 and all(r["status"] == "PASS" for r in index)
                else "PARTIAL"
            ),
            nominal_cells=len(measurements),
            planned_nominal_cells=16,
            attempts=index,
        ),
    )
    return sweep


if __name__ == "__main__":
    collect()
