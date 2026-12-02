"""Build the measured Stage 5 stage-local report, summary and reproducibility manifest."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from tools.cvw.post_x5.stage5.collect import (
    CAPACITIES,
    DICTIONARY,
    ORACLE,
    OUT,
    SEED,
    STAGE4,
    TILES,
    digest,
    read,
    rel,
    rows,
    write_json,
)

NAMES = {"2x4": "original 2×4", "4x2": "global 4×2", "mixed": "frozen mixed"}
CAPTION = {"2x4": "2×4", "4x2": "4×2", "mixed": "mixed"}


def number(value):
    return f"{int(value):,}"


def change(a, b):
    return f"{int(b) - int(a):+,}"


def report():
    selection = read(OUT / "selection.json")
    table = rows(OUT / "joint_cache_tiling.csv")
    units = rows(OUT / "joint_operator_counters.csv")
    matrix = {(int(r["capacity_kib"]), r["tile"]): r for r in table}
    fam = {
        (int(r["capacity_kib"]), r["tile"], r["family"]): r
        for r in rows(OUT / "joint_family_counters.csv")
    }
    family_names = ("Pointwise convolution", "Depthwise 3x3", "Depthwise 5x5")
    bestkey = (selection["fastest"]["capacity_kib"], selection["fastest"]["tile"])
    k, t = bestkey
    best = matrix[bestkey]
    original = matrix[16, "2x4"]
    smallfix = selection["best_small_cache"]
    ks, ts = smallfix["capacity_kib"], smallfix["tile"]
    small = matrix[ks, ts]
    eight = selection["best_8k"]
    eightrow = matrix[8, eight["tile"]]
    at64 = matrix[64, "2x4"]
    same = matrix[k, "2x4"]
    same16 = matrix[16, t]
    b, c = int(original["cycles"]), int(best["cycles"])
    sub = f"{NAMES[t]} at {k} KiB"
    capdiff = int(same16["cycles"]) - c
    swdiff = int(same["cycles"]) - c
    plotroot = "../../results/experiments/post-x5/stage-5"
    original_saving = b - int(matrix[64, "2x4"]["cycles"])
    mixed_saving = int(matrix[16, "mixed"]["cycles"]) - int(matrix[64, "mixed"]["cycles"])
    summary = f"""Across twelve matched full-model RTL points, {sub} ran in {number(c)} cycles, saving {number(b - c)} cycles ({(1 - c / b):.2%}, {b / c:.4f}×) against original 2×4 at 16 KiB. At fixed {k} KiB it saved {number(swdiff)} cycles over original 2×4. Holding its own ELF fixed, the change from 16 to {k} KiB saved {number(capdiff)} cycles. The corresponding additive interaction was {int(best["interaction_cycles"]):+,} cycles. The fastest configuration at or below 16 KiB was {NAMES[ts]} at {ks} KiB ({number(small["cycles"])} cycles). These are zero-additional-latency results with standard invocation boundaries. Geometry-specific area and timing require the matched Stage 8 cohort."""
    (ROOT / "docs/post-x5/stage-5-report-text.md").write_text(
        "# Proposed Stage 5 report text\n\n" + summary + "\n"
    )
    doc = [
        "# Stage 5 · Joint D-cache capacity and pointwise tiling",
        "",
        "**Independent measurement status: PASS.** " + summary,
        "",
        "## Measured matrix",
        "",
        "Each row holds geometry fixed. Each column holds the loaded software image fixed. Lower cycles are faster. Independent repeats confirm the fastest point and every other cell within 0.5% of it.",
        "",
        "| D-cache | Original 2×4 cycles | Global 4×2 cycles | Frozen mixed cycles | Global 4×2 interaction | Mixed interaction |",
        "|---:|---:|---:|---:|---:|---:|",
    ]
    for cap in CAPACITIES:
        cs = [number(matrix[cap, tile]["cycles"]) for tile in TILES]
        inter = [f"{int(matrix[cap, tile]['interaction_cycles']):+,}" for tile in ("4x2", "mixed")]
        doc.append("| " + " | ".join([f"{cap} KiB", *cs, *inter]) + " |")
    doc.extend(
        [
            "",
            "The 4 KiB original context point took 267,672,306 cycles. The fixed factorial comparison starts at 8 KiB. "
            "The six off-default global/mixed cells are new measurements. The fresh 16 KiB mixed control reproduced the Stage 4 full counter file byte for byte: 228,185,786 cycles and 166,985,509 retired instructions.",
            "",
            "For tile T and capacity K, the interaction in cycles is C(K,T) − C(K,2×4) − C(16,T) + C(16,2×4). Positive values mean the combined saving was smaller than the sum of the isolated savings. Negative values mean the combined saving was larger. The zero entries follow from the reference choice.",
            "",
            f"[Full counter matrix]({plotroot}/joint_cache_tiling.csv) · [Measured cycle matrix]({plotroot}/joint-matrix.pdf) · [Capacity response]({plotroot}/capacity-curves.pdf) · [Interaction]({plotroot}/tiling-interaction.pdf)",
            "",
            "## Capacity and software effects",
            "",
            "| Tile policy | 16→64 KiB cycles saved | 16→64 KiB speedup | Change in D-cache fills | Change in D-cache blocking cycles | Change in nominal AHB read bytes | Change in nominal AHB write bytes |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for tile in TILES:
        a, z = matrix[16, tile], matrix[64, tile]
        doc.append(
            f"| {NAMES[tile]} | {number(int(a['cycles']) - int(z['cycles']))} | {int(a['cycles']) / int(z['cycles']):.4f}× | "
            + " | ".join(
                change(a[col], z[col])
                for col in ("d_fills", "d_cache_wait", "ahb_read_bytes", "ahb_write_bytes")
            )
            + " |"
        )
    doc.extend(
        [
            "",
            f"Increasing capacity from 16 to 64 KiB saved {number(original_saving)} cycles on the original software and {number(mixed_saving)} on mixed software. The benefit of more capacity remained positive after tiling, but its absolute saving fell by {number(original_saving - mixed_saving)} cycles ({1 - mixed_saving / original_saving:.2%} of the original capacity saving).",
            "",
            f"At {k} KiB the fastest policy installed {number(best['d_read_fills'])} read lines and {number(best['d_write_fills'])} write lines. It recorded {number(best['d_writebacks'])} dirty writebacks and {number(best['load_use'])} load-use interlock events. Compare original 2×4 at the same geometry: {number(same['d_read_fills'])} read fills, {number(same['d_write_fills'])} write fills, {number(same['d_writebacks'])} writebacks and {number(same['load_use'])} load-use events. Serviced accesses, nominal AHB beat/byte counts, MPKI and the exclusive cycle partition are in the CSV. Cache-induced waits and pipeline hazards can overlap. The measured event totals describe the association with cycle changes; they do not reconstruct a mutually exclusive causal decomposition.",
            "",
            "## Operator contributions",
            "",
            "The following savings use original 2×4 at 16 KiB as the common reference. The capacity-only column changes geometry with the original binary. The policy-only column changes software at the winning geometry. The last column compares the two endpoints. Positive values are fewer cycles.",
            "",
            f"| Operator family | Original 16→{k} KiB | Tile change at {k} KiB | Endpoint saving |",
            "|---|---:|---:|---:|",
        ]
    )
    for label in (*family_names, "Other families and caller"):

        def cyc(cap, tile):
            if label in family_names:
                return int(fam[cap, tile, label]["cycles"])
            return int(matrix[cap, tile]["cycles"]) - sum(
                int(fam[cap, tile, ff]["cycles"]) for ff in family_names
            )

        a, mid, z = cyc(16, "2x4"), cyc(k, "2x4"), cyc(k, t)
        doc.append(f"| {label} | {a - mid:+,} | {mid - z:+,} | {a - z:+,} |")
    q = {(int(r["capacity_kib"]), r["tile"], r["symbol"]): r for r in units}
    endpoint = [
        (int(r["cycles"]) - int(q[k, t, symbol]["cycles"]), r["nodes"], r["family"])
        for (cap, tile, symbol), r in q.items()
        if cap == 16 and tile == "2x4" and r["nodes"]
    ]
    endpoint.sort(reverse=True)
    doc.extend(
        [
            "",
            "The largest individual measured savings were "
            + ", ".join(f"node {n} ({f}, {v:+,} cycles)" for v, n, f in endpoint[:3])
            + ". The least favorable node change was "
            + f"node {endpoint[-1][1]} ({endpoint[-1][2]}, {endpoint[-1][0]:+,} cycles saved). Read the per-unit file for every node and the caller residual.",
            "",
            f"[All unit counters]({plotroot}/joint_operator_counters.csv) · [All family counters]({plotroot}/joint_family_counters.csv) · [Operator comparison]({plotroot}/operator-families.pdf)",
            "",
            "## Small-cache decision and integration inputs",
            "",
            f"The fastest 8 KiB software was {NAMES[eight['tile']]} at {number(eight['cycles'])} cycles. Against original 2×4 at 64 KiB, its signed cycle difference (8 KiB candidate minus 64 KiB original) is {int(eightrow['cycles']) - int(at64['cycles']):+,}. The fastest at or below 16 KiB differs from that same 64 KiB original by {int(small['cycles']) - int(at64['cycles']):+,} cycles. At seed 1, the 16 KiB mixed configuration therefore finished {int(small['cycles']) / int(at64['cycles']) - 1:.2%} behind the 64 KiB original. It remains the software-scheduling control. No cache-area ranking follows from data capacity alone.",
            "",
            f"Carry {sub} as the opt-in cycle candidate and {NAMES[ts]} at {ks} KiB as the small-cache candidate. The production policy remains original 2×4 at 16 KiB. The manifest binds linked entry, return and output addresses, per-ELF Spike captures, binary and loaded-image hashes, Wally sources, geometry-specific simulator/config hashes and the full raw event/receipt identities.",
            "",
            f"[Selection and bridge contracts]({plotroot}/selection.json) · [Loaded program identities]({plotroot}/software_identities.json) · [Resolved RTL inventory]({plotroot}/host_identity.json)",
            "",
            "## Controls, alternatives and verification",
            "",
            "The original, global and mixed policies retire 167,729,178, 166,732,467 and 166,985,509 instructions respectively at every tested capacity for that policy. Mixed retains 2×4 at pointwise nodes 7, 11 and 16 and uses 4×2 at the other 29 eligible nodes. It was selected at 16 KiB in Stage 4 and held fixed throughout this experiment. Every point uses RV64IMC with the existing X5 hardware, a 16 KiB I-cache, four-way D-cache with 64-byte lines, 64-bit AHB, enabled predictor, 128 MiB RAM and zero configured extra latency. Four WSL geometries passed the original directed eviction, boundary, coherent-output and rejection fixtures.",
            "",
            "All accepted runs pass the exact 1,000-byte oracle for seed 1, clean target and simulator exits, the fatal check for any unblocked M-stage trap, independent Spike total and custom retirement counts, and the same 64 committed invocation windows. The Stage 2 and frozen Stage 4 original ELFs have identical allocated sections and PT_LOAD images despite different full-file hashes. The unchanged software retains its previous ISA, intermediate, seed-42 and sanitizer evidence by ELF identity. The documented zero-point Softmax reference failure remains a separate case. The retained Stage 4 global WSL simulator completed correctly. Its historical supervisor failed a keyword-argument check after simulation. Stage 4’s independent receipt validator accepted the underlying evidence, and the Stage 5 collector revalidates it directly. The exclusive cycle partition uses the Stage 1 dictionary. Actual AHB byte strobes, unique data reuse, hardware MAC utilization and trap counts as an independent event are unavailable from the monitor.",
            "",
            "Optional 4 KiB global/mixed runs and geometry-specific per-node policy tuning were omitted to preserve the predeclared factorial study. The rejected initial fixture attempt and its relocation-sensitive ELF hash appear in the run index. The first local overlay regression setup lacked the pinned Wally checkout; the complete 22-test rerun with that dependency and all seven collector acceptance/rejection tests passed.",
            "",
            f"[Reproduction](stage-5-reproduction.md) · [Run index]({plotroot}/run_index.json) · [Measurement schema]({plotroot}/schema.json) · [Independent review]({plotroot}/review.md)",
        ]
    )
    (ROOT / "docs/post-x5/stage-5.md").write_text("\n".join(doc) + "\n")


def records():
    selection = read(OUT / "selection.json")
    host = read(OUT / "host_identity.json")
    statuses = []
    for cell in selection["all_cells"].values():
        statuses.append(
            dict(
                status="PASS",
                tile=cell["tile"],
                capacity_kib=cell["capacity_kib"],
                kind="historical context" if cell["capacity_kib"] == 4 else "required matrix",
                receipt=cell["receipt"],
                events_sha256=cell["events_sha256"],
                cycles=cell["cycles"],
            )
        )
    statuses.extend(
        dict(kind="independent near-tie/winner repeat", **r) for r in selection["repeats"]
    )
    for k in CAPACITIES:
        statuses.append(
            dict(
                kind="geometry fixture",
                status="PASS",
                capacity_kib=k,
                receipt=rel(OUT / "remote/fixtures" / str(k) / "accepted.json"),
            )
        )
    for t in ("4x2", "mixed"):
        statuses.append(
            dict(
                kind="optional matrix",
                status="SKIPPED",
                tile=t,
                capacity_kib=4,
                reason="outside required matrix; original historical 4 KiB retained",
            )
        )
    statuses.extend(
        [
            dict(
                kind="optional geometry-specific tile policy",
                status="SKIPPED",
                reason="Fixed Stage 4 ELF comparison retained",
            ),
            dict(
                kind="initial 16 KiB fixture identity",
                status="REJECTED",
                reason="Whole ELF digest changed with linked symbol-table path; exact allocated/PT_LOAD and event verified in a subsequent attempt.",
                receipt=rel(OUT / "remote/rejected/a01/matrix-a01.log"),
            ),
            dict(
                kind="initial overlay regression environment",
                status="REJECTED",
                reason="Pinned Wally source missing from fresh worktree.",
                receipt=rel(OUT / "tests/overlay-preflight-missing-source.log"),
            ),
            dict(
                kind="existing CV-Wally regressions",
                status="PASS",
                tests=22,
                receipt=rel(OUT / "tests/overlay-regression.log"),
            ),
            dict(
                kind="Stage 5 receipt regressions",
                status="PASS",
                tests=7,
                receipt=rel(OUT / "tests/collector-regression.log"),
            ),
        ]
    )
    write_json(OUT / "run_index.json", dict(independent_status="PASS", runs=statuses))
    write_json(
        OUT / "run_manifest.json",
        dict(
            schema_version=1,
            independent_status="PASS",
            integration_status="separate Section 9 cohort",
            source_revision="f189906926d1acc5fccc17016f5647647634f4c3",
            primary_worker_commit="c8bbbc0",
            agent=dict(
                id="/root/joint_cache",
                model_requested="gpt-6.2-astra",
                effort_requested="high",
                dispatch_model="gpt-6.2-astra",
                dispatch_effort="high",
                backend_attestation="not independently exposed to specialist",
            ),
            input_sha256=SEED,
            output_sha256=ORACLE,
            output_bytes=1000,
            event_dictionary_sha256=DICTIONARY,
            logical_macs=385187552,
            eligible_pointwise_macs=338537472,
            pins=host["source_revisions"],
            verilator=host["verilator"],
            simulator_host=host["system"],
            simulator_workers=2,
            simultaneous_builds=1,
            build_jobs=4,
            geometry_source_inventory=rel(OUT / "host_identity.json"),
            time_window="committed M-stage entry inclusive to caller return exclusive",
            source_programs="Original Stage 2 and Stage 4 frozen WSL/linked full-model exports. All 64 unit windows are in each per-variant units.txt.",
            software_identities=rel(OUT / "software_identities.json"),
            source_policy=str((STAGE4 / "tile_selection.json").relative_to(ROOT)),
            mixed_policy_sha256=digest(STAGE4 / "tile_selection.json"),
            command_record="Every full-model run.json records simulator command, plusargs, linked scopes/retirements and Verilator release.",
            remote_project="/home/mat/code/arch_project-post-x5-s5-joint-a01",
            canonical_group="8,16,32,64 KiB × 2x4,4x2,mixed at 0 extra cycles",
            repeats_rule="All twelve cells considered; repeat fastest and each with C <= 1.005*C_fastest",
            software_regressions="Frozen Stage 4 two independent Spike captures, ordinary Spike, seed 42, native intermediates, ISA audit, sanitizer and checkpoint evidence retained by original ELF identity.",
            availability={
                "AHB byte strobes": "unavailable; AHB count denotes accepted nominal transfer bytes",
                "trap event count": "No separate counter. The bound testbench fatals on TrapM with !StallW, and the acceptance gate requires clean success.",
                "measured MAC utilization": "unavailable",
                "area/timing": "Stage 8 matched geometry join only",
            },
        ),
    )
    write_json(
        OUT / "schema.json",
        dict(
            version=1,
            joint_cache_tiling={
                "grain": "one full inference per verified (capacity_kib,tile), includes one original-only 4 KiB context",
                "primary_key": ["capacity_kib", "tile"],
                "event_counts": "Unsuffixed event names from the Stage 1 event_dictionary.json; integer counts. D-cache CacheMiss is line installation.",
                "retirement_counts": "x* columns are exact dynamic per-mnemonic counts. Fixed outputs/compiler/capture IDs are in selection and software identities. Spike load/store counts include postincrement forms.",
                "cpi": "cycles/instructions",
                "d_fills": "d_read_fills + d_write_fills + d_unclassified_fills",
                "d_accesses": "d_read_accesses + d_write_accesses",
                "d_mpki": "1000*d_fills/instructions",
                "d_fill_rate": "d_fills/d_accesses",
                "speedup_vs_*": "reference cycles / row cycles",
                "reduction_vs_*": "1 - row cycles / reference cycles",
                "reference_suffixes": {
                    "original_16": "original 2x4 at 16 KiB",
                    "same_tile_16": "same software at 16 KiB",
                    "original_same_geometry": "original 2x4 at the row geometry",
                },
                "interaction_cycles": "C(K,T) - C(K,2x4) - C(16,T) + C(16,2x4)",
                "footprint": "Allocated .text, .rodata and BSS bytes reported by the frozen linked Stage 4 image.",
                "hardware_id": "SHA-256 over sorted compact JSON of Wally pin, overlay-owned synthesis source hashes, resolved RTL/config identifier.",
            },
            joint_operator_counters={
                "grain": "64 complete linked operator windows and one caller residual per matrix row. Integer Stage 1 counts.",
                "nodes": "space-separated graph node numbers; caller residual has no graph node",
                "memory_instructions": "dynamic Spike load/store instructions; charged once",
                "logical_macs": "graph/schedule MAC count; packed retirement counts do not measure hardware utilization",
            },
            joint_family_counters={
                "grain": "Sum of unit rows by family at each (capacity,tile). Caller residual remains its own family."
            },
            phase="All timing here is measured zero-extra-latency at one simulator clock. Seconds, area estimates and clock frequency are outside these tables.",
        ),
    )


if __name__ == "__main__":
    report()
    records()
