"""Render post-X5 Stage 4 figures from completed, exact CSV measurements."""

import csv
import os
from pathlib import Path
import numpy as np
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import TwoSlopeNorm

ROOT = Path(__file__).resolve().parents[4]
OUT = Path(
    os.environ.get("SALT_STAGE4_RESULTS", ROOT / "results/experiments/post-x5/stage-4")
).resolve()
TILES = ["1x2", "1x4", "2x2", "2x4", "4x2"]
COLORS = ["#7e7199", "#00749e", "#bd6d28", "#343a40", "#188073"]


def load(name):
    with (OUT / name).open() as stream:
        return list(csv.DictReader(stream))


def export(f, name):
    for ext in ("svg", "pdf", "png"):
        f.savefig(
            OUT / f"{name}.{ext}", bbox_inches="tight", dpi=235, facecolor="white"
        )
    plt.close(f)


def render():
    plt.rcParams.update(
        {
            "font.size": 9,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "svg.fonttype": "none",
            "pdf.fonttype": 42,
        }
    )
    replay = [r for r in load("tile_replay_matrix.csv") if r["status"] == "PASS"]
    vals = {
        (int(r["node"]), r["effective"]): float(r["relative_cycles_vs_2x4"])
        for r in replay
    }
    nodes = sorted({n for n, t in vals})
    fig, axes = plt.subplots(1, 2, figsize=(7.7, 6.0), layout="constrained")
    norm = TwoSlopeNorm(
        vmin=min(min(vals.values()), 0.995), vcenter=1.0, vmax=max(vals.values())
    )
    for ax, half in zip(axes, np.array_split(nodes, 2)):
        values = np.array([[vals[int(n), t] for t in TILES] for n in half])
        im = ax.imshow(values, norm=norm, cmap="PuOr_r", aspect="auto")
        ax.set(
            xticks=range(len(TILES)),
            xticklabels=[t.replace("x", "×") for t in TILES],
            yticks=range(len(half)),
            yticklabels=[str(n) for n in half],
            xlabel="Pixels × output channels",
            ylabel="Pointwise node",
        )
        for i in range(len(half)):
            for j in range(len(TILES)):
                rgb = im.cmap(norm(values[i, j]))
                color = (
                    "white"
                    if (0.21 * rgb[0] + 0.72 * rgb[1] + 0.07 * rgb[2]) < 0.50
                    else "#20262b"
                )
                ax.text(
                    j,
                    i,
                    f"{values[i, j]:.2f}",
                    ha="center",
                    va="center",
                    fontsize=7.25,
                    color=color,
                )
    fig.suptitle("Complete-node RTL cycles relative to the same node at 2×4")
    export(fig, "node-tile-heatmap")
    fig, axes = plt.subplots(1, 2, figsize=(8.1, 3.2), layout="constrained")
    for t, c in zip(TILES, COLORS):
        rows = [r for r in replay if r["effective"] == t]
        for i, (field, xlabel) in enumerate(
            [
                ("node_symbol_bytes", "Linked node symbol (bytes)"),
                (
                    "repeated_direct_stack_accesses",
                    "Repeated SP-based accesses per 1,000 outputs",
                ),
            ]
        ):
            x = [float(r[field]) * (1000 / int(r["outputs"]) if i else 1) for r in rows]
            axes[i].scatter(
                x,
                [float(r["cycles_per_output"]) for r in rows],
                s=20,
                alpha=0.72,
                label=t.replace("x", "×"),
                color=c,
                edgecolor="white",
                linewidth=0.25,
            )
            axes[i].set(xlabel=xlabel, ylabel="RTL cycles per INT8 output")
            axes[i].grid(alpha=0.16)
    axes[1].set_xscale("symlog", linthresh=0.1)
    axes[0].legend(ncol=2, fontsize=7)
    fig.suptitle("Linked code, repeated stack accesses and complete-node runtime")
    export(fig, "cycles-footprint-stack")
    if not (OUT / "full_model_comparison.csv").exists():
        return
    full = load("full_model_comparison.csv")
    labels = [r["configuration"].replace("x", "×") for r in full]
    fig, ax = plt.subplots(figsize=(6, 2.8), layout="constrained")
    speeds = [float(r["speedup_vs_2x4"]) for r in full]
    bars = ax.barh(
        labels,
        speeds,
        color=[
            "#444e5b"
            if label == "2×4"
            else "#188073"
            if label == "mixed"
            else "#5987a7"
            for label in labels
        ],
    )
    ax.set(
        xlabel="Full-model cycle speedup over original X5", xlim=(0, max(speeds) * 1.22)
    )
    ax.axvline(1, color="#333333", linewidth=0.8, linestyle="--")
    ax.invert_yaxis()
    ax.bar_label(bars, labels=[f"{x:.4f}×" for x in speeds], padding=4)
    export(fig, "full-model-speedup")


if __name__ == "__main__":
    render()
