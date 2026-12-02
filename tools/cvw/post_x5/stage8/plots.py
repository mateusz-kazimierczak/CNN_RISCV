"""Render the matched DC/cycle figures from the validated Stage 8 tables."""

import csv
from pathlib import Path
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from .prepare import RESULTS

COLORS = {"B1": "#403252", "2x4": "#246394", "4x2": "#c86739", "mixed": "#19806c"}
MARK = {"B1": "s", "2x4": "o", "4x2": "^", "mixed": "D"}


def table(name):
    with (RESULTS / name).open() as f:
        return list(csv.DictReader(f))


def save(fig, name):
    fig.set_facecolor("white")
    for ext in ("pdf", "svg", "png"):
        fig.savefig(RESULTS / (name + "." + ext), dpi=180, bbox_inches="tight")
    plt.close(fig)


def main():
    plt.rcParams.update(
        {
            "font.size": 9,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.axisbelow": True,
            "svg.hashsalt": "post-x5-stage8",
        }
    )
    rows = table("performance_area.csv")
    qualified = [r for r in rows if r["area"]]
    unavailable = [r for r in rows if not r["area"]]
    caption = (
        "Open area and timing measurements: "
        + ", ".join(r["dcache_kib"] + " KiB" for r in unavailable)
        if unavailable
        else "All predefined geometries qualified at 25 ns."
    )
    fig, (a, b) = plt.subplots(
        1, 2, figsize=(8.5, 3.9), gridspec_kw={"width_ratios": [1, 1.4]}
    )
    for ax, dataset, title in (
        (a, qualified, "Full measured range"),
        (b, [r for r in qualified if r["policy"] != "B1"], "X5 software policies"),
    ):
        frontier = sorted(
            (r for r in dataset if r["pareto_among_qualified"] == "True"),
            key=lambda r: float(r["area"]),
        )
        if len(frontier) > 1:
            ax.plot(
                [float(r["area"]) / 1e6 for r in frontier],
                [int(r["cycles"]) / 1e6 for r in frontier],
                "--",
                color="#727a80",
                linewidth=1.2,
                label="Measured Pareto frontier",
            )
        for r in dataset:
            x = float(r["area"]) / 1e6
            y = int(r["cycles"]) / 1e6
            ax.scatter(
                x,
                y,
                marker=MARK[r["policy"]],
                color=COLORS[r["policy"]],
                s=38,
                zorder=3,
            )
            if ax is a and r["policy"] != "B1":
                continue
            ax.annotate(
                r["policy"] + " · " + r["dcache_kib"] + " KiB",
                (x, y),
                xytext=(5, 2),
                textcoords="offset points",
                fontsize=8,
            )
        ax.set_title(title, loc="left", fontsize=11)
        ax.margins(x=0.28, y=0.15)
        ax.set_xlabel("Mapped cell area (million library units)")
        ax.grid(axis="y", color="#e5e8ea")
    a.set_ylabel("Full inference cycles (millions)")
    if len([r for r in qualified if r["pareto_among_qualified"] == "True"]) > 1:
        a.legend(loc="upper right", fontsize=7, frameon=False)
    fig.suptitle(
        "Inference cycles versus mapped core area at 25 ns",
        x=0.07,
        ha="left",
        fontsize=13,
        weight="bold",
    )
    fig.text(0.07, 0.005, caption, fontsize=8)
    fig.tight_layout(rect=(0, 0.05, 1, 0.95))
    save(fig, "cycles-vs-area")
    fig, ax = plt.subplots(figsize=(7.8, 3.6))
    names = [r["policy"] + " · " + r["dcache_kib"] + " KiB" for r in rows]
    for i, r in enumerate(rows):
        if r["throughput_per_area_vs_X5"]:
            x = float(r["throughput_per_area_vs_X5"])
            ax.barh(i, x, color=COLORS[r["policy"]], height=0.58)
            ax.text(x + 0.014, i, f"{x:.3f}×", va="center")
        else:
            ax.text(
                0.02,
                i,
                "Awaiting qualified area",
                va="center",
                color="#5b646a",
                fontsize=8,
            )
    ax.set_yticks(range(len(names)), names)
    ax.invert_yaxis()
    ax.axvline(1, color="#68737d", lw=1, ls="--")
    ax.margins(x=0.13)
    ax.set_xlabel("Same-clock throughput per area relative to 16 KiB original X5")
    ax.set_title(
        "Measured performance per area", loc="left", fontsize=13, weight="bold"
    )
    ax.grid(axis="x", color="#e5e8ea")
    fig.tight_layout()
    save(fig, "normalized-throughput-area")
    parts = table("area_breakdown.csv")
    jobs = list(dict.fromkeys(r["job_id"] for r in parts))
    labels = [r["partition"] for r in parts if r["job_id"] == jobs[0]]
    colors = (
        "#3c6487",
        "#36958b",
        "#d4a448",
        "#87548c",
        "#ca734d",
        "#7792ae",
        "#b9bfc0",
    )
    fig, ax = plt.subplots(figsize=(8, 3.4))
    left = np.zeros(len(jobs))
    for part, color in zip(labels, colors):
        values = [
            float(
                next(
                    r["area"]
                    for r in parts
                    if r["job_id"] == job and r["partition"] == part
                )
            )
            / 1e6
            for job in jobs
        ]
        ax.barh(
            range(len(jobs)), values, left=left, color=color, label=part, height=0.52
        )
        left += np.array(values)
    names = [
        next(
            r["hardware"] + " · " + r["dcache_kib"] + " KiB"
            for r in parts
            if r["job_id"] == job
        )
        for job in jobs
    ]
    ax.set_yticks(range(len(jobs)), names)
    ax.invert_yaxis()
    ax.set_xlabel("Mapped cell area (million library units)")
    ax.grid(axis="x", color="#e5e8ea")
    ax.set_title(
        "Mapped area by disjoint hierarchy at 25 ns",
        loc="left",
        fontsize=13,
        weight="bold",
    )
    ax.legend(
        ncol=3, bbox_to_anchor=(0, -0.39), loc="upper left", fontsize=8, frameon=False
    )
    fig.tight_layout()
    save(fig, "matched-area-composition")
    sweep = [r for r in table("timing_sweep.csv") if r["slack_ns"]]
    if any(float(r["clock_ns"]) != 25 for r in sweep):
        fig, ax = plt.subplots(figsize=(6.5, 3.5))
        for hw, color in (("B0", "#403252"), ("X4", "#246394")):
            pts = sorted(
                (r for r in sweep if r["hardware"] == hw),
                key=lambda r: float(r["clock_ns"]),
            )
            ax.plot(
                [float(r["clock_ns"]) for r in pts],
                [float(r["slack_ns"]) for r in pts],
                ".-",
                color=color,
                label=hw,
            )
        ax.axhline(0, color="#656565", lw=0.9, ls="--")
        ax.set_xlabel("Tested target period (ns)")
        ax.set_ylabel("Reported setup slack (ns)")
        ax.legend(frameon=False)
        ax.set_title("Final DDC timing at tested target periods", loc="left")
        fig.tight_layout()
        save(fig, "clock-sweep")


if __name__ == "__main__":
    main()
