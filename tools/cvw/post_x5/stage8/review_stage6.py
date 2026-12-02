"""Independent D→B review using raw bytes, Spike histograms and terminal RTL logs."""

import argparse
from collections import Counter, defaultdict
import csv
import gzip
import io
import json
from pathlib import Path
import re

from tools.profile_spike import Elf
from tools.xdwmac8.contract import NAMES as BANK, decode as bank
from tools.xpostinc.contract import LOADS, STORES, decode as postinc
from tools.xqmac8.runtime import decode as qmac
from tools.xrequant.contract import decode as requant
from .prepare import RESULTS, digest, read, require, save

ORACLE = "6df1afb3691f347c05e8e671989c0c2121a6a295ec52a38b11c1422db03e070e"
FORMS = ["xqmac8", "xrequant", *BANK, *LOADS, *STORES]


def counters(path, elf):
    profile = (path / "run1.events.csv").read_bytes()
    require(
        profile == (path / "run2.events.csv").read_bytes(),
        "different repeated Spike event windows",
    )
    data = gzip.decompress((path / "run1.pcs.csv.gz").read_bytes())
    require(
        data == gzip.decompress((path / "run2.pcs.csv.gz").read_bytes()),
        "different repeated Spike PC histograms",
    )
    text = Elf(elf).allocated()[".text"]
    counts = defaultdict(Counter)
    for row in csv.DictReader(io.StringIO(data.decode())):
        event, pc, bits, size, n = (
            int(row[k]) for k in ("event_id", "pc", "bits", "length", "count")
        )
        offset = pc - text["address"]
        require(
            size in (2, 4)
            and n > 0
            and 0 <= offset <= text["size"] - size
            and int.from_bytes(text["bytes"][offset : offset + size], "little") == bits,
            "PC/ELF bytes disagree",
        )
        form = bank(bits, size) or postinc(bits, size)
        if qmac(bits, size):
            form = "xqmac8"
        if requant(bits, size):
            form = "xrequant"
        counts[event]["all"] += n
        if form:
            counts[event][form] += n
    events = list(csv.DictReader(io.StringIO(profile.decode())))
    require(len(events) == len(counts), "event coverage")
    for row in events:
        require(
            row["complete"] == "1"
            and row["status"] == row["faulted"] == "0"
            and counts[int(row["event_id"])]["all"] == int(row["total"]),
            "incomplete Spike event",
        )
    return [(r, counts[int(r["event_id"])]) for r in events]


def aggregated(c):
    return {k: c[k] for k in ("xqmac8", "xrequant", *BANK)} | {
        "xpostinc_load": sum(c[k] for k in LOADS),
        "xpostinc_store": sum(c[k] for k in STORES),
    }


def review_replays(proj, ev, work):
    selection = read(ev / "screen_selection.json")
    frozen = read(ev / "replay_selection.json")
    ref_geometry = read(
        proj
        / "results/experiments/post-x5/stage-4/full-rtl/local-mixed-a01/runs/events.json"
    )["geometry"]
    fixture = {}
    measured = defaultdict(dict)
    screen = defaultdict(int)
    files = []
    nwin = 0
    for p in sorted((ev / "replay").glob("*/*/receipt.json")):
        d, mode, label = p.parent, p.parent.name, p.parent.parent.name
        j = read(p)
        files.append(digest(p.read_bytes()))
        elf = work / "replay" / label / mode / "rv64/replay.elf"
        require(
            j["state"] == "PASS" and digest(elf.read_bytes()) == j["elf_sha256"],
            "incorrect replay ELF",
        )
        for key, name in [
            ("events_sha256", "events.json"),
            ("log_sha256", "rtl.log"),
            ("independent_sha256", "independent.json"),
            ("windows_sha256", "windows.txt"),
        ]:
            require(j[key] == digest((d / name).read_bytes()), name)
        s = read(d / "independent.json")
        raw = read(d / "events.json")
        require(
            raw["geometry"] == ref_geometry
            and j["simulator_sha256"]
            == digest((work / "soc/obj/Vkernel_window_tb").read_bytes()),
            "simulation hardware differs",
        )
        batches = (
            j["nodes"],
            s["pack_sha256"],
            s["oracle_manifest_sha256"],
            [r["input_hashes"] for r in s["rows"]],
            [r["output_hash"] for r in s["rows"]],
        )
        require(
            fixture.setdefault(mode, batches) == batches,
            "fixture identity/order differs",
        )
        stats = [(r, c) for r, c in counters(d, elf) if r["kind"] == "operator"]
        log = (d / "rtl.log").read_text()
        windows = re.findall(
            r"^WINDOW slot=(\d+) cycles=(\d+) instructions=(\d+) qmac=(\d+) requant=(\d+)$",
            log,
            re.M,
        )
        custom = re.findall(
            r"^CUSTOM slot=(\d+) postload=(\d+) poststore=(\d+) bank=([0-9 ]+)$",
            log,
            re.M,
        )
        guards = [line for line in log.splitlines() if line.startswith('{"fixture":')]
        ordinary = (d / "ordinary.out").read_text()
        require(
            "RTL_EXIT_PASS" in log
            and "compiler replay: PASS" in log
            and all((d / f).read_text() == ordinary for f in ("run1.out", "run2.out"))
            and guards
            == [l for l in ordinary.splitlines() if l.startswith('{"fixture":')],
            "terminal or guard records differ",
        )
        for i, (node, (event, c), w, ext, g, unit, info) in enumerate(
            zip(
                j["nodes"],
                stats,
                windows,
                custom,
                guards,
                raw["units"],
                s["rows"],
                strict=True,
            )
        ):
            nwin += 1
            saved = json.loads(g)
            codes = aggregated(c)
            require(
                list(map(int, w))
                == [i, unit["cycles"], c["all"], c["xqmac8"], c["xrequant"]]
                and int(ext[0]) == i
                and list(map(int, ext[1:3]))
                == [codes["xpostinc_load"], codes["xpostinc_store"]]
                and list(map(int, ext[3].split())) == [codes[k] for k in BANK]
                and info["opcodes"] == codes
                and unit["instructions"] == c["all"]
                and info["node"] == node
                and saved
                == {
                    "fixture": i,
                    "guards": True,
                    "bytes_compared": info["outputs"],
                    "first_difference": None,
                    "status": 0,
                },
                "Spike decode, RTL window or guarded output differs",
            )
            if node != 8:
                require(node not in measured[label], "duplicate contributing node")
                measured[label][node] = unit["cycles"]
                if mode == "screen":
                    screen[label] += unit["cycles"]
    require(
        sorted(files) == sorted(frozen["replay_receipts"]), "freeze receipt changed"
    )
    require(
        dict(screen) == {k: v["cycles"] for k, v in selection["scores"].items()},
        "screen score mismatch",
    )
    shortlist = sorted(
        (k for k in screen if k != "S0" and screen[k] < screen["S0"]),
        key=lambda k: (screen[k], k),
    )[:2]
    require(shortlist == selection["advance"], "screen shortlist mismatch")
    contestants = ["S0", *shortlist]
    nodes = set(measured["S0"])
    require(
        len(nodes) == 32 and all(set(measured[k]) == nodes for k in contestants),
        "missing nodes",
    )
    totals = {k: sum(measured[k].values()) for k in contestants}
    policy = {
        i: min(contestants, key=lambda k: (measured[k][i], k != "S0", k)) for i in nodes
    }
    require(
        frozen["global_replay_cycles"] == totals
        and min(totals, key=totals.get) == frozen["best_global"]
        and frozen["policy"] == {str(i): k for i, k in policy.items() if k != "S0"}
        and frozen["policy_replay_cycles"]
        == sum(measured[k][i] for i, k in policy.items()),
        "selection disagrees",
    )
    return {
        "batches": len(files),
        "checked_windows_including_depthwise_controls": nwin,
        "screen_cycles": dict(screen),
        "global_replay_cycles": totals,
        "frozen_layer_counts": dict(Counter(policy.values())),
        "policy_sha256": digest((ev / "replay_selection.json").read_bytes()),
    }


def review_full(ev, work, geometry):
    rows = {}
    for d in sorted((ev / "full-rtl").iterdir()):
        if not (d / "validation.json").exists():
            continue
        run = read(d / "runs/run.json")
        verify = read(d / "validation.json")
        label = verify["variant"]
        sw = ev / "software" / label
        if not sw.is_dir():
            sw = ev / "software" / ("S0" if label == "mixed" else label)
        elf = work / "full/attempts" / d.name / "inputs/X5.elf"
        require(sw.is_dir(), f"missing full build evidence at {sw}")
        profile = sw / "spike"
        h = digest(elf.read_bytes())
        require(
            run["status"] == verify["status"] == "PASS"
            and run["elf_sha256"] == h
            and h == read(sw / "elf-identity.json")["elf_sha256"],
            "full-model identity",
        )
        scope = counters(profile, elf)
        units = read(d / "inputs/units.json")
        events = read(d / "runs/events.json")
        require(
            events["geometry"] == geometry and len(scope) == len(units) + 1 == 65,
            "geometry/unit mismatch",
        )
        c = scope[0][1]
        metrics = read(d / "runs/metrics.json")
        require(
            scope[0][0]["kind"] == "region"
            and c["all"]
            == int(metrics["instructions"])
            == events["total"]["instructions"]
            and int(metrics["cycles"]) == events["total"]["cycles"],
            "full totals",
        )
        for (e, trace), u, measured in zip(
            scope[1:], units, events["units"], strict=True
        ):
            require(
                e["kind"] == "operator"
                and int(e["entry"]) == u["entry"]
                and int(e["return_pc"]) == u["return_pc"]
                and trace["all"] == u["instructions"] == measured["instructions"],
                "incorrect full linked window",
            )
        form_counts = {
            **read(d / "runs/custom-metrics.json"),
            **read(d / "runs/bank-metrics.json"),
        }
        require(
            aggregated(c) == {k: int(v) for k, v in form_counts.items()}
            and {k: c[k] for k in FORMS} == verify["verified_custom_counts"],
            "wrong full custom counts",
        )
        out = (d / "runs/output.bin").read_bytes()
        require(
            len(out) == 1000
            and digest(out) == ORACLE
            and out == (profile / "expected-output.bin").read_bytes(),
            "full oracle",
        )
        log = (d / "runs/simulation.log").read_text()
        require(
            "SUCCESS! All tests ran without failures." in log
            and "saved 1000 output bytes" in log,
            "full terminal log",
        )
        rows[d.name] = {
            "schedule": label,
            "cycles": int(metrics["cycles"]),
            "retired": c["all"],
            "elf_sha256": h,
            "events_sha256": digest((d / "runs/events.json").read_bytes()),
            "simulator_sha256": run["simulator_sha256"],
        }
    return rows


def test_evidence(ev, work):
    frozen = read(ev / "replay_selection.json")["policy"]
    total_reference_valid = 0
    source_names = (
        "graph_ir.json",
        "prepared_ir.json",
        "kernel_plan.json",
        "memory_plan.json",
        "constants.cc",
        "constants.h",
    )
    for k in ("S1", "S2", "S3", "S4", "layer"):
        software = ev / "software" / k
        require(
            read(software / "manifest.json")["pointwise_schedules"]
            == (frozen if k == "layer" else {i: k for i in frozen}),
            "generated schedule differs from freeze",
        )
        for f in source_names:
            require(
                (work / k / f).read_bytes() == (work / "S0" / f).read_bytes(),
                "frozen workload change",
            )
        for kind in ("native", "sanitized", "capture"):
            diff = read(software / kind / "differential.json")
            require(
                diff["status"] == "PASS" and len(diff["cases"]) == 8,
                "differential incomplete",
            )
            for case in diff["cases"]:
                valid = case["name"] != "zero_point"
                require(
                    case["status"] == (0 if valid else 2),
                    "unexpected differential result",
                )
                if kind == "capture":
                    require(
                        case["nodes_compared"] == (64 if valid else 62),
                        "intermediate comparison incomplete",
                    )
                    total_reference_valid += int(valid) * case["nodes_compared"]
                if case["name"] in ("baseline", "random_42") and kind in (
                    "native",
                    "sanitized",
                ):
                    p = work / k / kind / "captures" / case["name"] / "output.bin"
                    require(
                        digest(p.read_bytes()) == case["files"]["output.bin"],
                        "differential output changed",
                    )
        seed = read(software / "seed42/verification.json")
        require(
            seed["status"] == "PASS"
            and seed["seed"] == 42
            and seed["full_output_bytes_compared"] == 1000
            and seed["output_sha256"]
            == digest((work / k / "native/captures/random_42/output.bin").read_bytes()),
            "seed42",
        )
        if k != "layer":
            d = read(ev / "tests" / ("directed-" + k + "-a01.json"))
            require(
                d["status"] == "PASS"
                and len(d["shapes"]) == 10
                and {1, 2, 3, 4, 5, 6, 7, 8} == {x[0] for x in d["shapes"]},
                "tail fixture coverage",
            )
            for fname, h in [
                ("fixture.cc", "source_sha256"),
                ("native", "native_sha256"),
                ("test.elf", "elf_sha256"),
            ]:
                require(
                    digest((work / "directed" / (k + "-a01") / fname).read_bytes())
                    == d[h],
                    "directed artifact identity",
                )
    for obj in read(ev / "tests/unscheduled-equivalence.json").values():
        for component in ("segments", "allocated_sections"):
            require(
                obj["status"] == "PASS"
                and obj["frozen"][component] == obj["regenerated"][component],
                "default controls",
            )
    suites = {}
    for name in ("compiler-regressions-a01.log", "compiler-supplemental-a01.log"):
        txt = (ev / "tests" / name).read_text()
        require(txt.rstrip().endswith("OK"), "compiler suite failure")
        suites[name] = int(re.search(r"Ran (\d+) tests", txt)[1])
    require(
        read(ev / "tests/accumulator.json")["status"] == "PASS", "accumulator tests"
    )
    return {
        "directed_shapes_per_prototype": 10,
        "randomized_seed": "0x600513",
        "verified_reference_valid_intermediate_arrays": total_reference_valid,
        "valid_cases_per_build": 7,
        "expected_zero_point_status": 2,
        "compiler_suite_counts": suites,
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--stage6", required=True, type=Path)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    project = args.stage6.resolve()
    evidence = project / "results/experiments/post-x5/stage-6"
    work = project / "build/experiments/post-x5/stage-6"
    replay = review_replays(project, evidence, work)
    geo = read(
        project
        / "results/experiments/post-x5/stage-4/full-rtl/local-mixed-a01/runs/events.json"
    )["geometry"]
    full = review_full(evidence, work, geo)
    tests = test_evidence(evidence, work)
    chosen = read(evidence / "schedule_selection.json")
    candidate = min(
        (v for k, v in full.items() if "repeat" not in k), key=lambda row: row["cycles"]
    )
    repeat = full[chosen["repeat_attempt"]]
    require(
        chosen["status"] == "PASS"
        and chosen["choice"] == candidate["schedule"]
        and repeat == candidate
        and chosen["cycles"] == candidate["cycles"]
        and candidate["events_sha256"] == chosen["full_events_sha256"]
        and chosen["pre_full_selection_sha256"] == replay["policy_sha256"]
        and chosen["reference_cycles"] == full["mixed-s0-a01"]["cycles"]
        and chosen["canonical_output_sha256"] == ORACLE
        and not chosen["hardware_changed"]
        and chosen["elf_identity"]["elf_sha256"] == candidate["elf_sha256"],
        "selected repeated full run",
    )
    for name, sha in chosen["bridge_files"].items():
        require(
            digest((work / "full/inputs" / chosen["choice"] / name).read_bytes())
            == sha,
            "bridge export identity",
        )
    save(
        args.out,
        {
            "status": "PASS",
            "reviewer": "/root/matched_synthesis",
            "method": "Independent raw PC-to-ELF decode, matched fixture and guarded output, per-window crosschecks, recomputed replay selection and exact full-model repeat",
            "selection_sha256": digest(
                (evidence / "schedule_selection.json").read_bytes()
            ),
            "replay": replay,
            "tests": tests,
            "whole_model": full,
            "selected": candidate,
            "repeat_attempt": chosen["repeat_attempt"],
        },
    )
