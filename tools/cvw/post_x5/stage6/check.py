"""Verify compact Stage 6 receipts and selections independently of the build workspace."""

import csv
import gzip
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[4]
OUT = ROOT / "results/experiments/post-x5/stage-6"
OLD = ROOT / "results/experiments/post-x5/stage-4"
COUNTER = ROOT / "results/experiments/post-x5/stage-1/event_dictionary.json"


def read(p):
    return json.loads(p.read_text())


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def rows(p):
    with p.open() as f:
        return list(csv.DictReader(f))


def require(ok, message):
    if not ok:
        raise ValueError(message)


def check():
    selection = read(OUT / "schedule_selection.json")
    policy = read(OUT / "replay_selection.json")
    screen = read(OUT / "screen_selection.json")
    require(
        sha(OUT / "replay_selection.json") == selection["pre_full_selection_sha256"],
        "selection hash",
    )
    require(
        sha(COUNTER)
        == "4ab39532f6f962b9f549f6af9fd09b4943f86acad1b09b13a14f4e8997b29b55",
        "dictionary hash",
    )
    matrix = rows(OUT / "schedule_replay.csv")
    scores = {}
    scan = {}
    for receipt in sorted((OUT / "replay").glob("*/*/receipt.json")):
        f = receipt.parent
        group = f.parent.name
        b = f.name
        rr = read(receipt)
        independent = read(f / "independent.json")
        require(
            rr["state"] == "PASS"
            and rr["elf_sha256"] == read(f / "elf-identity.json")["elf_sha256"],
            str(receipt),
        )
        for k, fn in [
            ("events_sha256", "events.json"),
            ("independent_sha256", "independent.json"),
            ("log_sha256", "rtl.log"),
            ("windows_sha256", "windows.txt"),
        ]:
            require(rr[k] == sha(f / fn), str(f / fn))
        require(
            (f / "run1.events.csv").read_bytes() == (f / "run2.events.csv").read_bytes()
            and gzip.decompress((f / "run1.pcs.csv.gz").read_bytes())
            == gzip.decompress((f / "run2.pcs.csv.gz").read_bytes()),
            "Spike replay repeat",
        )
        results = [r for r in matrix if (r["schedule"], r["batch"]) == (group, b)]
        log = (f / "rtl.log").read_text()
        require(
            "RTL_EXIT_PASS" in log and "compiler replay: PASS" in log,
            "missing replay completion",
        )
        raw_windows = re.findall(
            r"^WINDOW slot=(\d+) cycles=(\d+) instructions=(\d+) qmac=(\d+) requant=(\d+)$",
            log,
            re.M,
        )
        ctr = read(f / "events.json")["units"]
        guarded = [
            json.loads(s) for s in log.splitlines() if s.startswith('{"fixture":')
        ]
        for i, (r, w, g, e, t) in enumerate(
            zip(results, raw_windows, guarded, ctr, independent["rows"], strict=True)
        ):
            require(
                int(r["node"]) == t["node"] == rr["nodes"][i]
                and (int(w[0]), int(w[1]), int(w[2]), int(w[3]), int(w[4]))
                == (
                    i,
                    e["cycles"],
                    t["instructions"],
                    t["opcodes"]["xqmac8"],
                    t["opcodes"]["xrequant"],
                ),
                f'{group} {b} node {r["node"]}',
            )
            require(
                g["guards"]
                and g["status"] == 0
                and g["first_difference"] is None
                and g["bytes_compared"] == t["outputs"],
                "replay output or guard",
            )
            require(
                all(str(value) == r[k] for k, value in e.items())
                and r["receipt_sha256"] == sha(receipt),
                "CSV differs from counters",
            )
            if t["node"] != 8:
                scores.setdefault(group, {})[t["node"]] = e["cycles"]
                if b == "screen":
                    scan[group] = scan.get(group, 0) + e["cycles"]
    require(
        {k: s["cycles"] for k, s in screen["scores"].items()} == scan, "screen sums"
    )
    finalist = sorted(
        (s for s in scan if s != "S0" and scan[s] < scan["S0"]), key=scan.get
    )[:2]
    require(finalist == screen["advance"], "screen ranking")
    candidates = ["S0", *finalist]
    ids = set(scores["S0"])
    require(
        len(ids) == 32 and all(set(scores[s]) == ids for s in candidates),
        "all-node coverage",
    )
    totals = {s: sum(scores[s].values()) for s in candidates}
    require(
        totals == policy["global_replay_cycles"]
        and min(totals, key=totals.get) == policy["best_global"],
        "global replay decision",
    )
    best = {n: min(candidates, key=lambda s: (scores[s][n], s != "S0", s)) for n in ids}
    require(
        {str(n): s for n, s in best.items() if s != "S0"} == policy["policy"],
        "layer replay decision",
    )
    full = rows(OUT / "full_model_comparison.csv")
    for r in full:
        f = OUT / "full-rtl" / r["attempt"]
        run = read(f / "runs/run.json")
        units = read(f / "inputs/units.json")
        ev = read(f / "runs/events.json")
        v = read(f / "validation.json")
        e = ev["total"]
        require(
            run["status"] == v["status"] == "PASS"
            and run["simulator_sha256"] == selection["simulator_sha256"]
            and run["events_sha256"]
            == v["events_sha256"]
            == sha(f / "runs/events.json"),
            "full run",
        )
        require(
            sha(f / "runs/output.bin") == selection["canonical_output_sha256"]
            and (f / "runs/output.bin").stat().st_size == 1000,
            "full output",
        )
        require(
            len(units) == len(ev["units"]) == 64
            and all(
                u["instructions"] == c["instructions"]
                for u, c in zip(units, ev["units"])
            ),
            "unit map",
        )
        require(
            all(str(value) == r[k] for k, value in e.items()),
            "full CSV differs from events",
        )
        require(
            int(r["saved_cycles_vs_mixed"]) == 228185786 - e["cycles"],
            "full cycle delta",
        )
        if r["schedule"] == "S0":
            require(
                (f / "runs/events.json").read_bytes()
                == (OLD / "full-rtl/local-mixed-a01/runs/events.json").read_bytes(),
                "historical mixed mismatch",
            )
    selected = [r for r in full if r["schedule"] == selection["choice"]]
    require(
        len(selected) == 2
        and selected[0]["events_sha256"] == selected[1]["events_sha256"]
        and selected[0]["elf_sha256"]
        == selected[1]["elf_sha256"]
        == selection["checkpoint"]["elf_sha256"],
        "winner repeat",
    )
    require(
        min(int(r["cycles"]) for r in full) == selection["cycles"] < 228185786,
        "full selection",
    )
    print(
        f"PASS: {len(matrix)} verified replay rows, {len(full)} complete RTL invocations, 64 operator windows each."
    )


if __name__ == "__main__":
    check()
