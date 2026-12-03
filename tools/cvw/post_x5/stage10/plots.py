"""Plot matched complete-operator cycle and interlock effects."""

import csv

import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt

from .screen import DEPTHWISE, POLICIES
from .select import RESULTS


def main():
    with (RESULTS / "screen.csv").open() as source:
        rows = list(csv.DictReader(source))
    plt.rcParams.update({"font.size": 10, "pdf.fonttype": 42, "svg.fonttype": "none",
                        "svg.hashsalt": "residual-kernels-stage10"})
    fig, ax = plt.subplots(figsize=(7.3, 3.6), layout="constrained")
    metrics = ("cycles", "load_use", "store_load_interlock")
    names = tuple(POLICIES)
    sums = {label: {metric: sum(int(row[metric]) for row in rows if row["label"] == label
                              and int(row["node"]) in DEPTHWISE)
                    for metric in metrics} for label in names}
    colors = ("#345a87", "#257f74", "#b66736")
    for i, (metric, name, color) in enumerate(zip(
        metrics, ("Cycles", "Load-use interlocks", "Store-to-load interlocks"), colors, strict=True
    )):
        change = [100 * (sums[label][metric] / sums["control"][metric] - 1)
                  for label in names]
        ax.bar([n + (i-1) * 0.23 for n in range(len(names))],
               change, width=0.23, label=name, color=color)
    ax.axhline(0, color="#45484b", linewidth=0.8)
    ax.set_xticks(range(len(names)), names)
    ax.set_ylabel("Change relative to baseline (%)")
    ax.set_title("Seven matched depthwise operator windows", loc="left")
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", color="#d9dce0")
    ax.set_axisbelow(True)
    ax.legend(frameon=False, ncols=3, loc="lower center", bbox_to_anchor=(0.5, -0.28))
    for suffix, metadata in (
        ("pdf", {"CreationDate": None, "ModDate": None}),
        ("svg", {"Date": None}),
        ("png", {}),
    ):
        fig.savefig(RESULTS / f"depthwise-screen.{suffix}", dpi=180, metadata=metadata)


if __name__ == "__main__":
    main()
