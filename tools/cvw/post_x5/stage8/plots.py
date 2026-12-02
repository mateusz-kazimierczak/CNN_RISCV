"""Render the matched DC/cycle figures from the validated Stage 8 tables."""

import csv
from matplotlib.lines import Line2D
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from .prepare import RESULTS

COLORS = {
    "B1": "#403252",
    "2x4": "#246394",
    "4x2": "#c86739",
    "mixed": "#19806c",
    "S4 mixed": "#a55b90",
    "scheduled mixed": "#765393",
}
MARK = {
    "B1": "s",
    "2x4": "o",
    "4x2": "^",
    "mixed": "D",
    "S4 mixed": "v",
    "scheduled mixed": "P",
}


def table(name):
    with (RESULTS / name).open() as f:
        return list(csv.DictReader(f))


def save(fig, name):
    fig.set_facecolor("white")
    for ext in ("pdf", "svg", "png"):
        metadata = {
            "pdf": {"CreationDate": None, "ModDate": None},
            "svg": {"Date": None},
        }
        fig.savefig(
            RESULTS / (name + "." + ext),
            dpi=180,
            bbox_inches="tight",
            metadata=metadata.get(ext),
        )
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
    waiting = sorted({int(r["dcache_kib"]) for r in unavailable})
    caption = (
        ("Area unavailable for " + ", ".join(str(n) + " KiB" for n in waiting) + ".")
        if waiting
        else "All four X4 cache capacities have verified 25 ns timing and area."
    )
    fig, (a, b) = plt.subplots(
        1, 2, figsize=(8.8, 4.1), gridspec_kw={"width_ratios": [1, 1.5]}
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
            )
        for r in dataset:
            x = float(r["area"]) / 1e6
            y = int(r["cycles"]) / 1e6
            ax.scatter(
                x,
                y,
                marker=MARK[r["policy"]],
                color=COLORS[r["policy"]],
                s=42,
                zorder=3,
            )
        ax.set_title(title, loc="left", fontsize=11)
        ax.margins(x=0.12, y=0.15)
        ax.set_xlabel("Mapped cell area (million library units)")
        ax.grid(axis="y", color="#e5e8ea")
    positions = {
        float(r["area"]) / 1e6: r["dcache_kib"]
        for r in qualified
        if r["hardware"] == "X4"
    }
    top = b.secondary_xaxis("top")
    top.set_xticks(list(positions), [str(v) + " KiB" for v in positions.values()])
    top.spines["top"].set_color("#c8cbd1")
    top.tick_params(length=0, pad=3, labelsize=8)
    b.set_title("X5 software policies", loc="left", fontsize=11, pad=21)
    a.set_ylabel("Full inference cycles (millions)")
    policies = list(dict.fromkeys(r["policy"] for r in qualified))
    handles = [
        Line2D([], [], color=COLORS[k], marker=MARK[k], ls="", label=k)
        for k in policies
    ]
    handles.append(Line2D([], [], color="#727a80", ls="--", label="Pareto frontier"))
    fig.legend(
        handles=handles,
        loc="lower center",
        bbox_to_anchor=(0.5, 0.03),
        ncol=4,
        frameon=False,
        fontsize=8,
    )
    fig.suptitle(
        "Inference cycles versus mapped core area at 25 ns",
        x=0.07,
        ha="left",
        fontsize=13,
        weight="bold",
    )
    fig.text(0.07, -0.01, caption, fontsize=8)
    fig.tight_layout(rect=(0, 0.17, 1, 0.97))
    save(fig, "cycles-vs-area")
    rows = sorted(
        rows, key=lambda r: (r["hardware"] != "B0", int(r["dcache_kib"]), r["policy"])
    )
    fig, ax = plt.subplots(figsize=(7.8, max(3.6, len(rows) * 0.28 + 1)))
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
    sweep = [
        r
        for r in table("timing_sweep.csv")
        if r["slack_ns"] or r["exploratory_slack_ns"]
    ]
    if any(float(r["clock_ns"]) != 25 for r in sweep):
        fig, ax = plt.subplots(figsize=(6.5, 3.5))
        for hw, kib, color in (
            ("B0", 16, "#403252"),
            ("X4", 16, "#246394"),
            ("X4", 64, "#b36335"),
        ):
            pts = sorted(
                (
                    r
                    for r in sweep
                    if r["hardware"] == hw
                    and int(r["dcache_kib"]) == kib
                    and r["slack_ns"]
                ),
                key=lambda r: float(r["clock_ns"]),
            )
            ax.plot(
                [float(r["clock_ns"]) for r in pts],
                [float(r["slack_ns"]) for r in pts],
                ".-",
                color=color,
                label=f"{hw} · {kib} KiB",
            )
            failed = [
                r
                for r in sweep
                if r["hardware"] == hw
                and int(r["dcache_kib"]) == kib
                and r["exploratory_slack_ns"]
            ]
            if failed:
                ax.scatter(
                    [float(r["clock_ns"]) for r in failed],
                    [float(r["exploratory_slack_ns"]) for r in failed],
                    c=color,
                    marker="x",
                    label=f"{hw} · {kib} KiB exploratory",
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
