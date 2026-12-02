"""Write the Stage 7 numerical analysis from the complete validated sweep."""

import csv
from pathlib import Path
from build import read, require
from collect import COHORTS, LEVELS
from verify import ROOT, OUT

LABEL = {
    ("B1", 16): "B1 scalar, 16 KiB",
    ("original", 16): "Original X5, 16 KiB",
    ("mixed", 16): "Mixed X5, 16 KiB",
    ("mixed", 64): "Mixed X5, 64 KiB",
}


def table(name):
    with (OUT / name).open() as f:
        return list(csv.DictReader(f))


def render():
    require(
        read(OUT / "run_index.json")["status"] == "PASS",
        "independent matrix incomplete",
    )
    rows = {
        (r["policy"], int(r["dcache_kib"]), int(r["extra_ram_wait_cycles"])): r
        for r in table("memory_latency_sweep.csv")
    }
    require(
        len(rows) == 16 and all(r["status"] == "PASS" for r in rows.values()),
        "unverified nominal rows",
    )

    def num(cohort, d, field="cycles"):
        return int(rows[(*cohort, d)][field])

    b1, orig, m16, m64 = COHORTS

    def slope(c, start, end):
        return (num(c, end) - num(c, start)) / (end - start)

    def speedy(a, b, d):
        return num(a, d) / num(b, d)

    output = [
        "## Fixed-cohort sensitivity",
        "",
        "All 16 nominal inferences and the independent repeat passed the oracle and retirement gates. Each simulated inference contributes 64 matched unit windows. The 20-cycle mixed 16 KiB repeat reproduced every invocation and unit event, all custom counters and all 1,000 output bytes.",
        "",
        "| Program and D-cache | Retirements | L=0 cycles | L=5 cycles | L=10 cycles | L=20 cycles | L=20 / L=0 |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for c in COHORTS:
        output.append(
            "| "
            + LABEL[c]
            + " | "
            + f"{num(c,0,'instructions'):,} | "
            + " | ".join(f"{num(c,d):,}" for d in LEVELS)
            + f" | {num(c,20)/num(c,0):.3f}× |"
        )
    output += [
        "",
        "The observed B1/original X5 speedup at the same per-beat wait was "
        + ", ".join(f"{speedy(b1,orig,d):.3f}× at L={d}" for d in LEVELS)
        + f". Raising L from 0 to 20 increased scalar B1 cycles by {num(b1,20)-num(b1,0):,} ({num(b1,20)/num(b1,0):.3f}×) and original X5 cycles by {num(orig,20)-num(orig,0):,} ({num(orig,20)/num(orig,0):.3f}×). Each extra RAM wait therefore consumes a larger share of the shorter X5 inference. B1 and X5 hold cache geometry, memory model and workload semantics fixed. The software image and the ISA extension hardware differ.",
        "",
        f"At L=20, switching from original to mixed tiling on the same 16 KiB hardware saved {num(orig,20)-num(m16,20):,} cycles ({speedy(orig,m16,20):.3f}×). "
        f"Keeping the mixed ELF fixed and increasing D-cache capacity from 16 to 64 KiB saved {num(m16,20)-num(m64,20):,} cycles ({speedy(m16,m64,20):.3f}×), "
        f"versus {num(m16,0)-num(m64,0):,} cycles at L=0 ({speedy(m16,m64,0):.3f}×).",
        "",
        "## Exposed waits and finite differences",
        "",
        "Each slope divides the change in full invocation cycles by the number of additional modeled wait edges per accepted RAM beat. The table shows the observed slope in millions of invocation cycles per extra wait edge and the absolute accepted bus traffic at L=20.",
        "",
        "| Program and D-cache | L=0→5 slope (M) | L=5→10 slope (M) | L=10→20 slope (M) | L=20 read beats | L=20 write beats | L=20 D-cache blocking edges |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for c in COHORTS:
        output.append(
            "| "
            + LABEL[c]
            + " | "
            + " | ".join(f"{slope(c,a,b)/1e6:.6f}" for a, b in zip(LEVELS, LEVELS[1:]))
            + " | "
            + " | ".join(
                f"{num(c,20,k):,}"
                for k in ["ahb_read_beats", "ahb_write_beats", "d_cache_wait"]
            )
            + " |"
        )
    balanced_waits = all(
        num(c, d, "ram_wait_edges")
        == d * (num(c, d, "ahb_read_beats") + num(c, d, "ahb_write_beats"))
        for c in COHORTS
        for d in LEVELS
        if d
    )
    stable = []
    changed = []
    for k in [
        "d_read_fills",
        "d_write_fills",
        "d_writebacks",
        "i_fills",
        "ahb_read_beats",
        "ahb_write_beats",
        "load_use",
        "store_load_interlock",
    ]:
        target = (
            stable
            if all(len({num(c, d, k) for d in LEVELS}) == 1 for c in COHORTS)
            else changed
        )
        target.append(k)
    output += [
        "",
        (
            "At each of the 12 positive fixed-cohort points, the observed RAM wait edges equal the configured delay multiplied by all accepted read and write beats in the invocation. "
            if balanced_waits
            else "The invocation boundaries can cut through an active transfer. "
        )
        + "Within each fixed ELF/geometry, all four waits produced identical counts for "
        + ", ".join(f"`{k}`" for k in stable)
        + "."
        + (
            (" Timing-dependent changes appeared in " + ", ".join(changed) + ".")
            if changed
            else ""
        ),
        "",
        f"Across the four rows, the largest absolute difference between the L=5→10 and L=10→20 slopes was {max(abs(slope(c,5,10)-slope(c,10,20)) for c in COHORTS):,.1f} invocation cycles per extra wait edge. "
        f"The corresponding largest difference between the L=0→5 and L=5→10 slopes was {max(abs(slope(c,0,5)-slope(c,5,10)) for c in COHORTS):,.1f}. "
        "The zero-delay boundary includes pre-existing RAM write-to-read waits, some of which overlap the first positive configured delay.",
        "",
        f"For the mixed 16 KiB ELF, the observer measured {num(m16,20,'ram_wait_edges'):,} RAM wait edges at L=20, "
        f"while the CPU counted {num(m16,20,'d_cache_wait'):,} D-cache blocking edges, {num(m16,20,'ifu_wait'):,} IFU wait edges and {num(m16,20,'load_use'):,} load-use interlocks. "
        f"The 64 KiB version encountered {num(m64,20,'ram_wait_edges'):,} RAM wait edges with the same retired instruction sequence. "
        "These counters have distinct boundaries. The mutually exclusive no-retirement partition remains available per unit and invocation in the CSVs.",
        "",
        "## Operator sensitivity",
        "",
        "Family rows sum disjoint complete operators in their original execution order. The invocation residual contains caller work outside those windows. Differences below are the change from L=0 to L=20 for each family on the same mixed ELF.",
        "",
        "| Family | 16 KiB additional cycles | 16 KiB slowdown | 64 KiB additional cycles | 64 KiB slowdown |",
        "|---|---:|---:|---:|---:|",
    ]
    fam = {
        (int(r["dcache_kib"]), r["family"]): r
        for r in table("memory_latency_families.csv")
        if r["policy"] == "mixed" and r["extra_ram_wait_cycles"] == "20"
    }
    for f in sorted(
        {k[1] for k in fam}, key=lambda name: -int(fam[16, name]["cycles_vs_zero"])
    ):
        a, b = fam[16, f], fam[64, f]
        output.append(
            f"| {f} | {int(a['cycles_vs_zero']):,} | {float(a['slowdown_vs_zero']):.3f}× | {int(b['cycles_vs_zero']):,} | {float(b['slowdown_vs_zero']):.3f}× |"
        )
    output += [
        "",
        f"Pointwise and depthwise operators together account for {(int(fam[16,'pointwise']['cycles_vs_zero'])+int(fam[16,'depthwise']['cycles_vs_zero']))/(num(m16,20)-num(m16,0)):.1%} of the mixed 16 KiB inference’s additional cycles. At 64 KiB their contributions are {int(fam[64,'pointwise']['cycles_vs_zero']):,} and {int(fam[64,'depthwise']['cycles_vs_zero']):,} cycles, respectively. An address-stream study should start with these operators and retain separate results for each geometry.",
        "",
        "## Recommendation",
        "",
        "Retain the frozen mixed ELF as the independent latency reference and compare scheduled software against it at the same cache and wait. At longer modeled waits, less line traffic has a substantially larger measured payoff. A later prefetch experiment is justified if address-stream measurements first demonstrate predictable lines early enough to hide latency. Measure accuracy, coverage, additional traffic, area and timing against both the 16 and 64 KiB controls. The current runs quantify exposed waits. Prefetch behavior and physical DRAM timing require separate measurements.",
        "",
        "The absolute-cycle and slowdown figure, same-delay B1 speedup, overlapping counters, bus traffic and family curves are archived as PDF, SVG and PNG under the Stage 7 results directory. The exact machine-readable contrasts are in `matched_contrasts.csv`. The independent peer verdict and repeat are in `tests/` and `run_index.json`.",
    ]
    doc = ROOT / "docs/post-x5/stage-7.md"
    original = doc.read_text().split("\n## Fixed-cohort sensitivity")[0].rstrip()
    doc.write_text(original + "\n\n" + "\n".join(output) + "\n")
    report_text = (
        f"Stage 7 measured the pinned Wally RAM's additional 0, 5, 10 and 20 wait cycles on each accepted 64-bit AHB read or write beat. "
        f"All 16 frozen-workload/geometry cells matched their own Spike retirements and 1,000-byte oracle. At L=20, B1, original X5 and frozen mixed X5 at 16 KiB took "
        f"{num(b1,20):,}, {num(orig,20):,} and {num(m16,20):,} cycles, respectively, versus {num(b1,0):,}, {num(orig,0):,} and {num(m16,0):,} at zero added wait. "
        f"With the same mixed ELF and a 64 KiB D-cache, the invocation took {num(m64,20):,} cycles at L=20 and {num(m64,0):,} at L=0. "
        f"The matched B1/original X5 speedup fell from {speedy(b1,orig,0):.3f}× to {speedy(b1,orig,20):.3f}×. Lower fill traffic reduced exposure to the modeled delay. "
        "Address predictability, prefetch benefit and physical DRAM timing remain unmeasured.\n"
    )
    (ROOT / "docs/post-x5/stage-7-report-text.md").write_text(report_text)


if __name__ == "__main__":
    render()
