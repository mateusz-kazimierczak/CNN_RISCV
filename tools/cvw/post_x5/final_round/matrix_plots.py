"""Plot the verified combined cache matrix at the common pre-layout target."""

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt

from .matrix_collect import OUT, csv_rows
from .matrix_run import CAPACITIES, WAITS, read, require

COLORS = {8: "#22796d", 16: "#345587", 32: "#b96c20"}


def save(fig, directory, name):
    for suffix, metadata in (("pdf", {"CreationDate": None, "ModDate": None}),
                              ("svg", {"Date": None}), ("png", {})):
        fig.savefig(directory / f"{name}.{suffix}", dpi=180, metadata=metadata)
    plt.close(fig)


def style(axis):
    axis.spines[["top", "right"]].set_visible(False)
    axis.grid(axis="y", color="#d9dce0")
    axis.set_axisbelow(True)


def plots(source):
    rows = csv_rows(source / "combined_cache_matrix.csv")
    require(read(source / "manifest.json")["nominal_cells"] == len(rows) == 12, "incomplete nominal matrix")
    points = {(int(row["dcache_kib"]), int(row["added_wait"])): row for row in rows}
    frontier = {(int(row["dcache_kib"]), int(row["added_wait"])): row
                for row in csv_rows(source / "pareto.csv")}
    directory = source / "figures"
    directory.mkdir(exist_ok=True)
    plt.rcParams.update({"font.size": 10, "pdf.fonttype": 42, "svg.fonttype": "none",
                        "svg.hashsalt": "post-x5-final-cache-matrix"})
    for field, title, ylabel, filename, scale in (
        ("final_cycles", "Combined X5 inference cycles", "Million RTL cycles", "cycles-vs-wait", 1e6),
        ("efficiency_vs_final_16k", "Throughput per mapped area at 25 ns", "Relative to combined 16 KiB", "efficiency-vs-wait", 1),
    ):
        fig, axis = plt.subplots(figsize=(6.4, 3.9), layout="constrained")
        for capacity in CAPACITIES:
            values = [float(points[capacity, wait][field]) / scale for wait in WAITS]
            axis.plot(WAITS, values, marker="o", color=COLORS[capacity], label=f"{capacity} KiB")
        if field == "efficiency_vs_final_16k":
            axis.axhline(1, color="#6d7379", linewidth=0.8, linestyle=":", zorder=0)
            for wait in WAITS:
                pair = sorted((float(points[cap, wait][field]), cap) for cap in CAPACITIES)[-2:]
                if pair[-1][0] / pair[0][0] - 1 < 0.005:
                    value, cap = pair[-1]
                    axis.annotate(f"{cap} KiB · {value:.6f}×", (wait, value), xytext=(-9, 12),
                                  textcoords="offset points", ha="right", fontsize=8, color=COLORS[cap])
        axis.set(title=title, ylabel=ylabel, xlabel="Added RAM wait cycles per AHB beat", xticks=WAITS)
        style(axis)
        axis.legend(frameon=False)
        save(fig, directory, filename)

    fig, axes = plt.subplots(1, 2, figsize=(8.2, 3.6), layout="constrained")
    for wait, axis in zip((0, 20), axes, strict=True):
        efficient = [cap for cap in CAPACITIES if frontier[cap, wait]["nondominated"] == "True"]
        axis.plot([float(points[c, wait]["area"]) / 1e6 for c in efficient],
                  [float(points[c, wait]["final_cycles"]) / 1e6 for c in efficient],
                  color="#90969c", linewidth=0.9, zorder=1, label="Nondominated")
        for capacity in CAPACITIES:
            point = points[capacity, wait]
            area, cycles = (float(point[k]) / 1e6 for k in ("area", "final_cycles"))
            color = COLORS[capacity]
            axis.scatter(area, cycles, s=55, edgecolor=color,
                         facecolor=color if capacity in efficient else "none", zorder=2)
            axis.annotate(f"{capacity} KiB", (area, cycles), xytext=(0, 8),
                          textcoords="offset points", ha="center", fontsize=8)
        axis.set(title=f"{wait} added waits per beat", xlabel="Million mapped cell-area units", ylabel="Million RTL cycles")
        axis.margins(x=0.16, y=0.22)
        style(axis)
    fig.suptitle("Combined X5 latency–area frontier at the qualified 25 ns target")
    save(fig, directory, "latency-area-frontier")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=OUT)
    plots(parser.parse_args().source)
