"""Draw Stage 5 figures from the checked CSVs. All panels use full-invocation RTL cycles."""

import argparse
import csv
import os
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.ticker import FixedLocator, FuncFormatter

os.environ.setdefault("SOURCE_DATE_EPOCH", "1796169600")
plt.rcParams.update(
    {
        "font.size": 9,
        "font.family": "DejaVu Sans",
        "axes.spines.right": False,
        "axes.spines.top": False,
        "axes.titlelocation": "left",
        "svg.hashsalt": "stage5",
        "axes.labelcolor": "#253441",
        "text.color": "#182530",
        "axes.edgecolor": "#89969f",
    }
)
TILES = ("2x4", "4x2", "mixed")
CAP = (8, 16, 32, 64)
LABEL = {"2x4": "Original 2×4", "4x2": "Global 4×2", "mixed": "Frozen mixed"}
COLORS = {"2x4": "#75727a", "4x2": "#d06936", "mixed": "#176c84"}


def read(file):
    with file.open(newline="") as stream:
        return list(csv.DictReader(stream))


def save(fig, path):
    for fmt in ("pdf", "svg", "png"):
        fig.savefig(path.with_suffix("." + fmt), bbox_inches="tight", dpi=200)
    plt.close(fig)


def figures(root):
    result = {(int(r["capacity_kib"]), r["tile"]): r for r in read(root / "joint_cache_tiling.csv")}

    def values(kib, tile, name):
        return int(result[kib, tile][name])

    fig, ax = plt.subplots(figsize=(6.4, 3.2), layout="constrained")
    grid = np.array([[values(k, t, "cycles") / 1e6 for k in CAP] for t in TILES])
    image = ax.imshow(grid, cmap="Blues", aspect="auto", vmin=grid.min() - 6, vmax=grid.max() + 4)
    for i, t in enumerate(TILES):
        for j, k in enumerate(CAP):
            rgb = np.array(image.cmap(image.norm(grid[i, j]))[:3])
            linear = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
            luminance = linear @ np.array([0.2126, 0.7152, 0.0722])
            ax.text(
                j,
                i,
                f"{values(k, t, 'cycles'):,}",
                ha="center",
                va="center",
                fontsize=9,
                color="white" if luminance < 0.179 else "#101820",
            )
    ax.set(
        xticks=range(4),
        xticklabels=CAP,
        yticks=range(3),
        yticklabels=[LABEL[t] for t in TILES],
        xlabel="D-cache capacity (KiB)",
        title="Full-inference RTL cycles",
    )
    for s in ax.spines.values():
        s.set_visible(False)
    ax.tick_params(length=0)
    save(fig, root / "joint-matrix")
    fig, ax = plt.subplots(figsize=(6.4, 3.8), layout="constrained")
    for tile, marker in zip(TILES, "osD", strict=True):
        ks = (4, *CAP) if tile == "2x4" else CAP
        ax.plot(
            ks,
            [values(k, tile, "cycles") / 1e6 for k in ks],
            marker=marker,
            markersize=5.5,
            color=COLORS[tile],
            label=LABEL[tile],
            linewidth=2.2,
        )
    ax.set_xscale("log", base=2)
    ax.xaxis.set_major_locator(FixedLocator([4, *CAP]))
    ax.xaxis.set_major_formatter(FuncFormatter(lambda x, _: str(int(x))))
    ax.set(
        xlabel="D-cache capacity (KiB, doubling at each step)",
        ylabel="Full-inference cycles (millions)",
        title="Capacity response with each binary held fixed",
    )
    ax.grid(axis="y", alpha=0.2)
    ax.legend(frameon=False)
    save(fig, root / "capacity-curves")
    fig, ax = plt.subplots(figsize=(6.4, 3.7), layout="constrained")
    x = np.arange(len(CAP))
    for shift, t in ((-0.18, "4x2"), (0.18, "mixed")):
        ys = [values(k, t, "interaction_cycles") / 1e6 for k in CAP]
        ax.bar(x + shift, ys, 0.34, label=LABEL[t], color=COLORS[t])
    ax.axhline(0, linewidth=0.9, color="#454c56")
    ax.set(
        xticks=x,
        xticklabels=CAP,
        xlabel="D-cache capacity (KiB)",
        ylabel="Interaction (millions of cycles)",
        title="Departure from additive cycle savings",
    )
    ax.grid(axis="y", alpha=0.2)
    ax.legend(frameon=False)
    save(fig, root / "tiling-interaction")
    families = {
        (int(r["capacity_kib"]), r["tile"], r["family"]): int(r["cycles"])
        for r in read(root / "joint_family_counters.csv")
    }
    fastest = min((r for (k, t), r in result.items() if k in CAP), key=lambda r: int(r["cycles"]))
    alt = (int(fastest["capacity_kib"]), fastest["tile"])
    cases = [(16, "2x4"), (16, "mixed"), (alt[0], "2x4"), alt]
    cases = list(dict.fromkeys(cases))
    fig, ax = plt.subplots(figsize=(6.6, 3.8), layout="constrained")
    keys = ("Pointwise convolution", "Depthwise 5x5", "Depthwise 3x3")
    colors = ("#246882", "#d57947", "#85a59a", "#aab0ba")
    left = np.zeros(len(cases))
    for j, title in enumerate((*keys, "All other + caller")):
        if j < 3:
            v = np.array([families[k, t, title] / 1e6 for k, t in cases])
        else:
            v = np.array([values(k, t, "cycles") / 1e6 for k, t in cases]) - left
        ax.barh(range(len(cases)), v, left=left, height=0.63, label=title, color=colors[j])
        left += v
    ax.set(
        yticks=range(len(cases)),
        yticklabels=[f"{k} KiB · {LABEL[t]}" for k, t in cases],
        xlabel="Full-inference cycles (millions)",
        title="Which operator families account for the cycle totals",
    )
    ax.invert_yaxis()
    ax.legend(frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=2)
    save(fig, root / "operator-families")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    figures(p.parse_args().root)
