"""Reciprocal review of Stage 5 raw events, ELF controls, fixtures, reported interactions and ranking."""

import argparse
from collections import Counter
import csv
from hashlib import sha256
import json
import math
from pathlib import Path
import subprocess


def read(path):
    return json.loads(path.read_text())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def table(path):
    with path.open() as file:
        return list(csv.DictReader(file))


def review(repo, commit):
    repo = repo.resolve()
    require(
        subprocess.check_output(
            ["git", "-C", repo, "rev-parse", "HEAD"], text=True
        ).strip()
        == commit,
        "unfrozen worktree",
    )
    b = repo / "results/experiments/post-x5"
    s5 = b / "stage-5"
    s4 = b / "stage-4"
    require(
        not subprocess.check_output(
            [
                "git",
                "-C",
                repo,
                "status",
                "--porcelain",
                "--",
                "results/experiments/post-x5/stage-5",
                "tools/cvw/post_x5/stage5",
            ]
        ),
        "uncommitted Stage 5 evidence",
    )
    csvrows = {
        (int(r["capacity_kib"]), r["tile"]): r
        for r in table(s5 / "joint_cache_tiling.csv")
    }
    require(len(csvrows) == 13, "required 12 cells plus 4 KiB reference")
    unitrows = {
        (int(r["capacity_kib"]), r["tile"], r["symbol"]): r
        for r in table(s5 / "joint_operator_counters.csv")
    }
    gates = {}
    ids = read(s5 / "software_identities.json")
    ref_ids = {"mixed": "mixed-wsl-a01", "4x2": "global-wsl-a01", "2x4": "baseline-a01"}
    keys = sorted(csvrows)
    refconfig = b / "stage-2/configs/X5-d16k-w4-l64.vh"
    totals = {}
    for cap, tile in keys:
        source = s5 / "remote/attempts" / f"{tile}-{cap}-a01"
        hist = b / "stage-2/receipts" / f"X5-d{cap}k-w4-l64"
        frozen = s4 / "full-rtl" / ref_ids[tile]
        stats = read(s4 / "receipts" / tile / "software/full-summary-summary.json")
        new = tile != "2x4" and (cap != 16 or tile == "mixed")
        if not new:
            source = hist if tile == "2x4" else frozen
        run = read(source / "runs/run.json")
        events = read(source / "runs/events.json")
        raw = read(source / "runs/metrics.json")
        total = events["total"]
        tbl = csvrows[cap, tile]
        log = (source / "runs/simulation.log").read_text()
        require(
            all(int(tbl[k]) == v for k, v in total.items())
            and int(raw["cycles"]) == total["cycles"]
            and int(raw["instructions"])
            == total["instructions"]
            == int(stats["inference"]["instructions"]["value"]),
            f"full primary measurement {tile}/{cap}",
        )
        require(
            run["status"] == "PASS"
            and "SUCCESS! All tests ran without failures." in log
            and run["workload"]["pass_text"] in log
            and "Unexpected trap pc=" not in log
            and len((source / "runs/output.bin").read_bytes()) == 1000
            and digest(source / "runs/output.bin")
            == run["output_sha256"]
            == "6df1afb3691f347c05e8e671989c0c2121a6a295ec52a38b11c1422db03e070e",
            f"application correctness {tile}/{cap}",
        )
        require(
            read(source / "runs/custom-metrics.json")
            | read(source / "runs/bank-metrics.json")
            == run["workload"]["custom_instructions"]
            == run["metrics"]["custom_instructions"],
            "raw custom counts",
        )
        require(
            run["events_sha256"] == digest(source / "runs/events.json")
            and run["simulator_sha256"] == run["expected_simulator_sha256"],
            "simulator or event hash",
        )
        config = b / "stage-2/configs" / f"X5-d{cap}k-w4-l64.vh"
        require(
            config.read_text()
            == refconfig.read_text().replace(
                "localparam DCACHE_WAYSIZEINBYTES = 32'd4096;",
                f"localparam DCACHE_WAYSIZEINBYTES = 32'd{cap*256};",
            ),
            "noncapacity configuration edit",
        )
        require(
            run["integration"]["config_sha256"] == digest(config)
            and events["geometry"]["d_sets"] == cap * 4
            and events["geometry"]["ram_latency"] == 0
            and events["geometry"]["d_ways"] == 4
            and events["geometry"]["d_line_bytes"] == 64
            and events["geometry"]["i_sets"] == 64,
            "elaboration",
        )
        if new:
            require(
                run["integration"] == read(hist / "runs/run.json")["integration"]
                and run["simulator_sha256"]
                == read(hist / "runs/run.json")["simulator_sha256"]
                and run["elf_sha256"] == stats["elf_sha256"]
                and run["workload"] == read(frozen / "inputs/contract.json")["X5"],
                "new ELF/RTL independence",
            )
            for f in ["units.txt", "units.json", "capture.json", "contract.json"]:
                require(
                    (source / "inputs" / f).read_bytes()
                    == (frozen / "inputs" / f).read_bytes(),
                    "Stage 4 contract changed",
                )
            fx = s5 / "remote/fixtures" / str(cap)
            require(
                digest(fx / "events.json") == digest(hist / "fixtures/events.json")
                and read(fx / "verification.json")["cases"]
                == read(hist / "fixtures/verification.json")["cases"]
                and (fx / "correct-output.bin").read_bytes()
                == bytes((i ^ 90) & 255 for i in range(1000)),
                "geometry fixture",
            )
        elif tile == "2x4":
            require(
                ids["2x4"]["loaded_image_sha256"]
                == ids["stage2_original"]["loaded_image_sha256"]
                and ids["stage2_original"]["elf_sha256"] == run["elf_sha256"],
                "historical original identity",
            )
        u = read(frozen / "inputs/units.json")
        require(len(events["units"]) == len(u) == 64, "64 windows")
        for measured, i in zip(events["units"], u, strict=True):
            require(
                measured["instructions"] == i["instructions"]
                and all(
                    int(unitrows[cap, tile, i["symbol"]][k]) == v
                    for k, v in measured.items()
                ),
                "raw node row",
            )
        require(
            all(
                total[k] - sum(u[k] for u in events["units"])
                == int(unitrows[cap, tile, "a0_invoke"][k])
                for k in total
            ),
            "invocation residual",
        )
        require(
            sum(total[k] for k in total if k.startswith("no_retire_"))
            + total["instructions"]
            == total["cycles"],
            "cycle conservation",
        )
        if cap == 16:
            require(
                digest(source / "runs/events.json")
                == digest(frozen / "runs/events.json"),
                "zero revisit",
            )
        totals[cap, tile] = total["cycles"]
        gates[f"{tile}-{cap}"] = run["events_sha256"]
    for k, t in keys:
        x = totals[k, t]
        expected = x - totals[k, "2x4"] - totals[16, t] + totals[16, "2x4"]
        r = csvrows[k, t]
        require(
            int(r["interaction_cycles"]) == expected
            and math.isclose(float(r["speedup_vs_original_16"]), totals[16, "2x4"] / x)
            and math.isclose(float(r["speedup_vs_same_tile_16"]), totals[16, t] / x)
            and math.isclose(
                float(r["speedup_vs_original_same_geometry"]), totals[k, "2x4"] / x
            ),
            "unmatched derived ratio",
        )
    ranked = sorted((key for key in keys if key[0] != 4), key=totals.get)
    winner = ranked[0]
    near = [key for key in ranked if totals[key] * 1000 <= totals[winner] * 1005]
    small = min((key for key in ranked if key[0] <= 16), key=totals.get)
    selection = read(s5 / "selection.json")
    for key, expected in [("fastest", winner), ("best_small_cache", small)]:
        s = selection[key]
        require((s["capacity_kib"], s["tile"]) == expected, "selection ranking")
    repeats = sorted((s5 / "remote/attempts").glob("*repeat*/runs"))
    repeated = []
    for path in repeats:
        s = read(path.parent / "status.json")
        k, t = s["kib"], s["tile"]
        repeated.append((k, t))
        require(
            read(path / "run.json")["status"] == "PASS"
            and digest(path / "events.json") == gates[f"{t}-{k}"]
            and digest(path / "output.bin")
            == "6df1afb3691f347c05e8e671989c0c2121a6a295ec52a38b11c1422db03e070e",
            "independent repeat",
        )
    require(set(near) <= set(repeated), "near-tie repeat coverage")
    return dict(
        status="PASS",
        reviewed_commit=commit,
        cells=len(keys),
        nominal_operator_windows=64 * len(keys),
        fastest=list(winner),
        best_small=list(small),
        near_ties=near,
        repeated=repeated,
        raw_events=gates,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("repo", type=Path)
    p.add_argument("commit")
    a = p.parse_args()
    print(json.dumps(review(a.repo, a.commit), indent=2))
