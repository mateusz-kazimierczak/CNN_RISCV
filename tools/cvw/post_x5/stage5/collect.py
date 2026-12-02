"""Validate raw Stage 2/4/5 evidence and derive the fixed capacity-by-tiling matrix."""

import argparse
import csv
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from tools.cvw.post_x5.stage1 import check_events, read, require
from tools.cvw.post_x5.stage2 import Geometry, rewrite_config
from tools.cvw.run import digest, write_json
from tools.cvw.post_x5.stage5.worker import CONTROL, ORACLE, SEED

BASE = ROOT / "results/experiments/post-x5"
OUT = BASE / "stage-5"
STAGE2 = BASE / "stage-2"
STAGE4 = BASE / "stage-4"
TILES = ("2x4", "4x2", "mixed")
CAPACITIES = (8, 16, 32, 64)
SCOPE = "invocation M-stage entry commit inclusive to caller return-site commit exclusive"
DICTIONARY = "4ab39532f6f962b9f549f6af9fd09b4943f86acad1b09b13a14f4e8997b29b55"


def rel(path):
    return str(path.relative_to(ROOT))


def rows(path):
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream))


def csv_out(path, records):
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)


def normalized_digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def historical_geometry(kib):
    return STAGE2 / "receipts" / f"X5-d{kib}k-w4-l64"


def software(tile):
    path = STAGE4 / "full-rtl" / CONTROL[tile]
    profiles = STAGE4 / "receipts" / tile / "software"
    manifest = read(profiles / "full-summary-summary.json")
    gate = read(path / "validation.json")
    capture = read(path / "inputs/capture.json")
    require(
        manifest["gates"]["repeat_histograms_identical"]
        and manifest["gates"]["full_output_bytes_compared"] == 1000
        and gate["status"] == "PASS"
        and gate["verified_custom_counts"] == capture["individual_custom_counts"]
        and manifest["capture_id"] == capture["capture_id"]
        and capture["input_sha256"] == SEED,
        "frozen software capture or individual opcode identities differ",
    )
    return path, manifest, capture


def checked_run(kib, tile, folder, origin, identities):
    reference, summary, capture = software(tile)
    inputs = reference / "inputs"
    contract = read(inputs / "contract.json")
    work = contract["X5"]
    units = read(inputs / "units.json")
    geo = Geometry(kib, 4, 64)
    old = historical_geometry(kib)
    original = read(old / "runs/run.json")
    run = read(folder / "run.json")
    metric = read(folder / "metrics.json")
    events = read(folder / "events.json")
    total = events["total"]
    validation = read(reference / "validation.json")
    require(
        identities[tile]["input_files"]["X5.elf"]
        == work["elf_sha256"]
        == identities[tile]["elf_sha256"]
        == summary["elf_sha256"],
        "captured software ELF differs",
    )
    if origin == "Stage 2":
        require(
            identities["stage2_original"]["elf_sha256"] == run["elf_sha256"]
            and identities["stage2_original"]["loaded_image_sha256"]
            == identities["2x4"]["loaded_image_sha256"],
            "unmatched historical 2x4 executable image",
        )
        hcontract = ROOT / "tools/cvw/x5_workloads.json"
        require(
            run["workload"] == read(hcontract)["X5"]
            and run["contract_sha256"] == digest(hcontract),
            "Stage 2 contract changed",
        )
    else:
        require(
            work == run["workload"]
            and run["contract_sha256"] == digest(inputs / "contract.json")
            and work["elf_sha256"] == run["elf_sha256"],
            "software contract mismatch",
        )
    for field in (
        "entry",
        "return",
        "output_address",
        "custom_instructions",
        "expected_instructions",
    ):
        require(
            work[field] == run["workload"][field], "workload boundary or count differs: " + field
        )
    require(
        run["status"] == "PASS"
        and run["expected_simulator_sha256"] == run["simulator_sha256"]
        and run["events_sha256"] == digest(folder / "events.json"),
        "run status or hash",
    )
    basehw = read(reference / "runs/run.json")["integration"]
    expected_files = dict(basehw["files_sha256"])
    config = "config/" + basehw["configuration"] + "/config.vh"
    configfile = STAGE2 / "configs" / ("X5-" + geo.label + ".vh")
    expected_files[config] = digest(configfile)
    baseconfig = STAGE2 / "configs/X5-d16k-w4-l64.vh"
    require(
        configfile.read_text() == rewrite_config(baseconfig.read_text(), geo)
        and expected_files
        == (run["integration"]["files_sha256"] | {config: run["integration"]["config_sha256"]})
        and run["integration"]["wally_revision"] == basehw["wally_revision"]
        and expected_files[config] == run["integration"]["config_sha256"]
        and events["geometry"] == geo.elaborated,
        "cache geometry or other RTL/monitor source differs",
    )
    if origin != "Stage 4":
        require(
            run["simulator_sha256"] == original["simulator_sha256"]
            and run["integration"] == original["integration"],
            "Stage 2 simulator or source mismatch",
        )
    if origin == "Stage 5":
        for name in ("contract.json", "capture.json", "units.txt", "units.json"):
            require(
                digest(folder.parent / "inputs" / name) == identities[tile]["input_files"][name],
                "export changed: " + name,
            )
        fixture = folder.parents[2] / "fixtures" / str(kib)
        accepted = read(fixture / "accepted.json")
        require(
            accepted["status"] == "PASS"
            and accepted["fixture_loaded_image_equal"]
            and accepted["config_sha256"] == expected_files[config]
            and accepted["simulator_sha256"] == run["simulator_sha256"]
            and digest(fixture / "events.json")
            == digest(old / "fixtures/events.json")
            == accepted["events_sha256"]
            and digest(fixture / "verification.json") == accepted["verification_sha256"]
            and read(fixture / "verification.json")["cases"]
            == read(old / "fixtures/verification.json")["cases"]
            and digest(fixture.parent / (str(kib) + ".S")) == accepted["source_sha256"]
            and (fixture / "correct-output.bin").read_bytes()
            == bytes((i ^ 0x5A) & 255 for i in range(1000)),
            "fresh geometry fixture evidence differs",
        )
        status = read(folder.parent / "status.json")
        require(
            status["status"] == "PASS"
            and status["events_sha256"] == run["events_sha256"]
            and status["kib"] == kib
            and status["tile"] == tile,
            "incorrect attempt status",
        )
        if kib == 16:
            require(
                run["events_sha256"] == validation["events_sha256"], "fresh 16 KiB baseline differs"
            )
    require(
        run["output_bytes_compared"] == 1000
        and run["output_sha256"] == digest(folder / "output.bin") == ORACLE
        and run["profile_units_sha256"]
        == capture["unit_map_sha256"]
        == digest(inputs / "units.txt")
        and digest(inputs / "units.json") == capture["metadata_sha256"],
        "oracle or linked PC map mismatch",
    )
    log = (folder / "simulation.log").read_text()
    require(
        work["pass_text"] in log
        and "SUCCESS! All tests ran without failures." in log
        and "Unexpected trap pc=" not in log
        and "PROJECT saved 1000 output bytes" in log,
        "application or simulator exit",
    )
    counts = read(folder / "custom-metrics.json") | read(folder / "bank-metrics.json")
    require(
        counts == work["custom_instructions"] == run["metrics"]["custom_instructions"]
        and validation["linked_postincrement_sites"].keys() == {"xldpi", "xsbpi"}
        and int(counts["xpostinc_load"]) == capture["individual_custom_counts"]["xldpi"]
        and int(counts["xpostinc_store"]) == capture["individual_custom_counts"]["xsbpi"],
        "Spike / raw RTL custom buckets disagree",
    )
    require(
        metric["scope"] == run["metrics"]["scope"] == SCOPE
        and total["instructions"]
        == int(metric["instructions"])
        == int(work["expected_instructions"])
        and total["cycles"] == int(metric["cycles"]) == int(run["metrics"]["cycles"]),
        "invocation measurement mismatch",
    )
    check_events(total)
    require(
        all(total[key] == int(counts[key]) for key in ("xqmac8", "xrequant", "xdwmac8")),
        "event monitor and precise retirement monitors differ",
    )
    require(len(events["units"]) == len(units) == 64, "missing unit")
    for counter, unit, profile in zip(events["units"], units, summary["units"], strict=True):
        check_events(counter, whole_invocation=False)
        require(
            profile["symbol"] == unit["symbol"]
            and counter["xqmac8"] == profile["expected_xqmac8_instructions"]
            and counter["xrequant"] == profile["expected_xrequant_instructions"]
            and counter["xdwmac8"] == profile["expected_xdwmac8_instructions"].get("xdwmac8", 0),
            "unit arithmetic retirement mismatch",
        )
        require(counter["instructions"] == unit["instructions"], "unit retirement mismatch")
    require(
        all(sum(c[k] for c in events["units"]) <= n for k, n in total.items()),
        "unit sum exceeds inference",
    )
    return run, events, summary, capture


def data(root=OUT):
    identities = read(root / "software_identities.json")
    host = read(root / "host_identity.json")
    require(host["status"] == "PASS", "source inventory missing")
    require(
        digest(BASE / "stage-1/event_dictionary.json")
        == digest(STAGE4 / "hardware/event_dictionary.json")
        == DICTIONARY,
        "event dictionary mismatch",
    )
    stage2_rows = {row["point"]: row for row in rows(STAGE2 / "cache_sweep.csv")}
    stage4_rows = {row["configuration"]: row for row in rows(STAGE4 / "full_model_comparison.csv")}
    families = {
        row["symbol"]: row["family"] for row in rows(BASE / "stage-1/operator_counters.csv")
    }
    matrix, operators, receipts, repeat_rows = {}, [], {}, []
    for kib, tile in [(4, "2x4")] + [(k, t) for k in CAPACITIES for t in TILES]:
        if tile == "2x4":
            folder = historical_geometry(kib) / "runs"
            source = "Stage 2"
        elif tile == "4x2" and kib == 16:
            folder = STAGE4 / "full-rtl" / CONTROL[tile] / "runs"
            source = "Stage 4"
        else:
            folder = root / "remote/attempts" / f"{tile}-{kib}-a01" / "runs"
            source = "Stage 5"
        run, events, summary, capture = checked_run(kib, tile, folder, source, identities)
        total = events["total"]
        if kib == 16:
            require(
                int(stage4_rows[tile]["cycles"]) == total["cycles"]
                and run["events_sha256"]
                == digest(STAGE4 / "full-rtl" / CONTROL[tile] / "runs/events.json"),
                "retained 16 KiB cell differs",
            )
        if tile == "2x4":
            require(
                all(int(stage2_rows[f"X5-d{kib}k-w4-l64"][k]) == n for k, n in total.items()),
                "retained Stage 2 matrix differs",
            )
        key = f"{tile}-{kib}"
        counts = capture["individual_custom_counts"]
        info = summary["inference"]
        access = total["d_read_accesses"] + total["d_write_accesses"]
        fills = sum(total[k] for k in ("d_read_fills", "d_write_fills", "d_unclassified_fills"))
        row = dict(
            capacity_kib=kib,
            tile=tile,
            status="PASS",
            source=source,
            sets=kib * 4,
            ways=4,
            line_bytes=64,
            **total,
            d_fills=fills,
            d_accesses=access,
            d_mpki=fills * 1000 / total["instructions"],
            d_fill_rate=fills / access,
            cpi=total["cycles"] / total["instructions"],
        )
        row.update(counts)
        row.update(
            logical_macs=int(info["logical_macs"]["value"]),
            memory_instructions=int(info["memory_instructions"]["value"]),
            load_instructions=int(info["mix"]["load"]["value"]),
            store_instructions=int(info["mix"]["store"]["value"]),
        )
        row.update(
            {k: int(stage4_rows[tile][k]) for k in ("text_bytes", "rodata_bytes", "bss_bytes")}
        )
        validated_sources = dict(run["integration"]["files_sha256"])
        validated_sources["config/" + run["integration"]["configuration"] + "/config.vh"] = run[
            "integration"
        ]["config_sha256"]
        cpu_files = {p: s for p, s in validated_sources.items() if not p.startswith("testbench/")}
        geometry_id = host["geometries"][str(kib)]
        archived_files = dict(host["stage4_resolved_rtl_config"])
        archived_files[host["active_config"]] = run["integration"]["config_sha256"]
        require(
            normalized_digest(archived_files) == geometry_id["resolved_rtl_config_sha256"]
            and len(archived_files) == geometry_id["hash_bound_files"]
            and all(archived_files[p] == value for p, value in cpu_files.items()),
            "resolved RTL identity mismatch",
        )
        hw = dict(
            wally_revision=run["integration"]["wally_revision"],
            overlay_synthesis_files_sha256=cpu_files,
            resolved_rtl_config_sha256=geometry_id["resolved_rtl_config_sha256"],
        )
        contract = dict(
            capacity_kib=kib,
            ways=4,
            line_bytes=64,
            tile=tile,
            cycles=total["cycles"],
            instructions=total["instructions"],
            config_sha256=run["integration"]["config_sha256"],
            hardware_id=normalized_digest(hw),
            hardware=hw,
            simulator_sha256=run["simulator_sha256"],
            elf_sha256=run["elf_sha256"],
            loaded_image_sha256=identities[tile]["loaded_image_sha256"],
            contract_sha256=run["contract_sha256"],
            capture_id=run["workload"]["capture_id"],
            verified_stage4_export_elf_sha256=identities[tile]["elf_sha256"],
            unit_map_sha256=run["profile_units_sha256"],
            events_sha256=run["events_sha256"],
            receipt=rel(folder / "run.json"),
            receipt_sha256=digest(folder / "run.json"),
            entry=run["workload"]["entry"],
            return_pc=run["workload"]["return"],
            output_address=run["workload"]["output_address"],
            canonical_output_sha256=ORACLE,
        )
        receipts[key] = contract
        row.update(
            {
                k: contract[k]
                for k in (
                    "hardware_id",
                    "config_sha256",
                    "elf_sha256",
                    "loaded_image_sha256",
                    "simulator_sha256",
                    "events_sha256",
                    "receipt",
                )
            }
        )
        matrix[kib, tile] = row
        unit_rows = []
        for counters, unit in zip(events["units"], summary["units"], strict=True):
            info = unit["metrics"]
            unit_rows.append(
                dict(
                    capacity_kib=kib,
                    tile=tile,
                    symbol=unit["symbol"],
                    nodes=" ".join(map(str, unit["nodes"])),
                    family=families[unit["symbol"]],
                    implementation=unit["implementation"],
                    logical_macs=int(info["logical_macs"]["value"]),
                    memory_instructions=int(info["memory_instructions"]["value"]),
                    **counters,
                )
            )
        remainder = {
            k: row[k] - sum(unit[k] for unit in unit_rows)
            for k in ("logical_macs", "memory_instructions", *total)
        }
        require(all(n >= 0 for n in remainder.values()), "negative invocation overhead")
        unit_rows.append(
            dict(
                capacity_kib=kib,
                tile=tile,
                symbol="a0_invoke",
                nodes="",
                family="Invocation overhead",
                implementation="caller outside the 64 windows",
                **remainder,
            )
        )
        operators.extend(unit_rows)
    for (kib, tile), r in matrix.items():
        c, c16, ct, base = (
            x["cycles"] for x in (r, matrix[16, tile], matrix[kib, "2x4"], matrix[16, "2x4"])
        )
        r.update(
            speedup_vs_original_16=base / c,
            reduction_vs_original_16=1 - c / base,
            speedup_vs_same_tile_16=c16 / c,
            reduction_vs_same_tile_16=1 - c / c16,
            speedup_vs_original_same_geometry=ct / c,
            reduction_vs_original_same_geometry=1 - c / ct,
            interaction_cycles=c - ct - c16 + base,
        )
    for folder in sorted((root / "remote/attempts").glob("*repeat*/runs")):
        status = read(folder.parent / "status.json")
        k, t = status["kib"], status["tile"]
        r, ev, _, _ = checked_run(k, t, folder, "Stage 5", identities)
        require(r["events_sha256"] == matrix[k, t]["events_sha256"], "repeat differs")
        repeat_rows.append(
            dict(
                capacity_kib=k,
                tile=t,
                status="PASS",
                cycles=ev["total"]["cycles"],
                events_sha256=r["events_sha256"],
                receipt=rel(folder / "run.json"),
            )
        )
    return matrix, operators, receipts, repeat_rows


def collect(root=OUT):
    matrix, operators, receipts, repeats = data(root)
    ordered = sorted(
        (r for r in matrix.values() if r["capacity_kib"] in CAPACITIES), key=lambda r: r["cycles"]
    )
    best = ordered[0]
    near = [r for r in ordered if 1000 * r["cycles"] <= 1005 * best["cycles"]]
    repeat_keys = {(r["capacity_kib"], r["tile"]) for r in repeats}
    require(
        all((r["capacity_kib"], r["tile"]) in repeat_keys for r in near),
        "missing winner or near-tie repeat",
    )

    def identifier(r):
        return receipts[f"{r['tile']}-{r['capacity_kib']}"]

    best16 = min((r for r in ordered if r["capacity_kib"] == 16), key=lambda r: r["cycles"])
    best8 = min((r for r in ordered if r["capacity_kib"] == 8), key=lambda r: r["cycles"])
    small = min((r for r in ordered if r["capacity_kib"] <= 16), key=lambda r: r["cycles"])
    selection = dict(
        status="PASS",
        policy="Lowest measured cycles among twelve fixed cells. Repeat all cells within 0.5% of the fastest. Small cache means at most 16 KiB; show the fastest 8 KiB as a separate capacity option.",
        fastest=identifier(best),
        best_small_cache=identifier(small),
        best_16k=identifier(best16),
        best_8k=identifier(best8),
        frozen_mixed_16=receipts["mixed-16"],
        near_ties=list(map(identifier, near)),
        repeats=repeats,
        all_cells=receipts,
        area_basis="Capacity only. Candidate area requires matched Stage 8 synthesis.",
        optional_geometry_specific_policy="SKIPPED: fixed Stage 4 policies only",
        production_default="original 2x4, 16 KiB",
    )
    csv_out(root / "joint_cache_tiling.csv", list(matrix.values()))
    csv_out(root / "joint_operator_counters.csv", operators)
    families = defaultdict(list)
    for unit in operators:
        families[unit["capacity_kib"], unit["tile"], unit["family"]].append(unit)
    family_rows = []
    for (k, t, family), units in families.items():
        tally = {
            key: sum(u[key] for u in units)
            for key in units[0]
            if key not in ("capacity_kib", "tile", "symbol", "nodes", "family", "implementation")
        }
        family_rows.append(dict(capacity_kib=k, tile=t, family=family, **tally))
    csv_out(root / "joint_family_counters.csv", family_rows)
    write_json(root / "selection.json", selection)
    return selection


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=OUT)
    a = p.parse_args()
    print(json.dumps(collect(a.root.resolve())["fastest"], indent=2))
