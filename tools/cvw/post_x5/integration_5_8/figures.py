"""Render the cross-stage performance and memory sensitivity figures from raw receipts."""

import argparse
import csv
import json
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.ticker import MaxNLocator

from .baselines import OUTPUT, read, require
from .comparisons import receipt

COLORS = {
    "Original 2×4": "#62686b",
    "Frozen mixed": "#b85511",
    "Scheduled mixed": "#17658b",
}


def rows_from_receipts(entries):
    baseline = read(OUTPUT / "baseline.json")
    rows = []
    identities = {}
    unique = set()
    for item in entries:
        label = item["software"]
        r, e = receipt(item["receipt"], baseline)
        geo = e["geometry"]
        kib = geo["d_ways"] * geo["d_sets"] * geo["d_line_bytes"] // 1024
        delay = geo["ram_latency"]
        key = label, kib, delay
        require(
            key not in unique and key == (label, item["dcache_kib"], item["delay"]),
            "duplicate or unmatched plot row",
        )
        unique.add(key)
        require(
            identities.setdefault(label, r["elf_sha256"]) == r["elf_sha256"],
            "software changed between plotted cells",
        )
        total = e["total"]
        rows.append(
            {
                **item,
                "cycles": total["cycles"],
                "instructions": total["instructions"],
                "load_use": total["load_use"],
                "d_cache_wait": total["d_cache_wait"],
                "elf_sha256": r["elf_sha256"],
                "events_sha256": r["events_sha256"],
            }
        )
    return rows


def save(fig, folder, name):
    metadata = {"pdf": {"CreationDate": None, "ModDate": None}, "svg": {"Date": None}}
    for ext in ("pdf", "svg", "png"):
        fig.savefig(
            folder / (name + "." + ext),
            bbox_inches="tight",
            dpi=180,
            metadata=metadata.get(ext),
        )
    plt.close(fig)


def axes():
    fig, ax = plt.subplots(figsize=(7.2, 4.4), layout="constrained")
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", color="#dadcde", linewidth=0.65)
    ax.set_axisbelow(True)
    ax.yaxis.set_major_locator(MaxNLocator(nbins=6))
    ax.set_ylabel("Full inference (million RTL cycles)")
    return fig, ax


def render(rows, folder):
    capacities = sorted({r["dcache_kib"] for r in rows})
    fig, ax = axes()
    for label, color in COLORS.items():
        points = sorted(
            (r["dcache_kib"], r["cycles"] / 1e6)
            for r in rows
            if r["software"] == label and r["delay"] == 0
        )
        if points:
            x, y = zip(*points, strict=True)
            ax.plot(x, y, label=label, marker="o", color=color, linewidth=2)
            for k, c in points:
                ax.annotate(
                    f"{c:.2f}",
                    (k, c),
                    xytext=(0, 7),
                    textcoords="offset points",
                    ha="center",
                    color=color,
                    fontsize=9,
                )
    ax.set_xticks(capacities, [f"{k} KiB" for k in capacities])
    ax.set_xlabel("D-cache capacity, four ways and 64-byte lines")
    ax.set_title(
        "Effect of scheduling and D-cache capacity at zero added delay", loc="left"
    )
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, -0.33), ncols=3, frameon=False)
    ax.margins(x=0.14, y=0.15)
    save(fig, folder, "cache-and-scheduling")
    fig, ax = axes()
    latency_capacities = sorted({r["dcache_kib"] for r in rows if r["delay"] > 0})
    shapes = ("o", "s", "^", "D")
    for k, marker in zip(latency_capacities, shapes):
        for label in ("Frozen mixed", "Scheduled mixed"):
            pts = {
                r["delay"]: r["cycles"] / 1e6
                for r in rows
                if r["dcache_kib"] == k and r["software"] == label
            }
            if not pts:
                continue
            delays = [0, 5, 10, 20]
            vals = [pts.get(v, math.nan) for v in delays]
            ax.plot(
                delays,
                vals,
                label=f"{label} · {k} KiB",
                marker=marker,
                linestyle="-" if label == "Scheduled mixed" else "--",
                color=COLORS[label],
                linewidth=1.8,
                markerfacecolor="white" if k == latency_capacities[0] else COLORS[label],
            )
    ax.set_xlabel("Additional modeled wait cycles per accepted RAM beat")
    ax.set_xticks([0, 5, 10, 20])
    ax.set_title("Frozen and scheduled mixed software under memory delay", loc="left")
    ax.legend(frameon=False, fontsize=9)
    save(fig, folder, "scheduled-latency")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--inputs", type=Path, default=OUTPUT / "figure_receipts.json")
    p.add_argument("--destination", type=Path, default=OUTPUT)
    a = p.parse_args()
    rows = rows_from_receipts(json.loads(a.inputs.read_text()))
    a.destination.mkdir(parents=True, exist_ok=True)
    with (a.destination / "combined_performance.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    plt.rcParams.update(
        {
            "font.size": 10,
            "pdf.fonttype": 42,
            "svg.fonttype": "none",
            "svg.hashsalt": "post-x5-integration-5-8",
        }
    )
    render(rows, a.destination)
