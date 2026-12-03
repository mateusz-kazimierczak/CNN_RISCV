"""Plot complete trace coverage and idle-span bounds."""

import json

import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt

from .collect import OUT


def main():
    source = json.loads((OUT / "trace/analysis.json").read_text())["windows"]
    nodes = ("36", "37", "58")
    misses = [source[node]["observed_counts"]["observed_misses"] for node in nodes]
    plt.rcParams.update({"font.size": 10, "pdf.fonttype": 42, "svg.fonttype": "none",
                        "svg.hashsalt": "wally-pointwise-locality"})
    fig, (distribution, feasibility) = plt.subplots(1, 2, figsize=(9.2, 3.9),
                                                    layout="constrained")
    totals = [0.0 for _ in nodes]
    for label, color, column in (
        ("Weights", "#3b638b", "weights_misses"),
        ("Input", "#298778", "input_misses"),
        ("Parameters", "#ad652e", "descriptor_and_bias_misses"),
        ("Other", "#88888c", None),
    ):
        values = ([100 * source[node]["classification"].get(column, 0) / misses[i]
                   for i,node in enumerate(nodes)] if column else [100-n for n in totals])
        distribution.bar(nodes, values, bottom=totals, color=color, label=label)
        totals = [a+b for a,b in zip(totals, values, strict=True)]
    distribution.set_title("Demand misses by address region", loc="left")
    for i, (name, key, color) in enumerate((
        ("Predicted", "covered_misses", "#3b638b"),
        ("8-cycle idle span", "covered_with_idle_8cycle_span", "#298778"),
        ("168-cycle idle span", "covered_with_idle_168cycle_span", "#ad652e"),
    )):
        values = [100 * source[node]["prefetch"]["next_line"].get(key, 0) / misses[j]
                  for j,node in enumerate(nodes)]
        feasibility.bar([j + 0.23*(i-1) for j in range(3)], values, width=0.23,
                        label=name, color=color)
    feasibility.set_xticks(range(3), nodes)
    feasibility.set_title("Idealized next-line coverage", loc="left")
    for ax in (distribution, feasibility):
        ax.set_xlabel("Operator node")
        ax.set_ylabel("Observed demand misses (%)")
        ax.set_ylim(0, 100)
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(axis="y", color="#d9dce0")
        ax.set_axisbelow(True)
        ax.legend(frameon=False, fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.22),
                  ncols=2)
    for suffix, metadata in (
        ("pdf", {"CreationDate": None, "ModDate": None}),
        ("svg", {"Date": None}),
        ("png", {}),
    ):
        fig.savefig(OUT / f"trace-prefetch-bounds.{suffix}", dpi=180, metadata=metadata)


if __name__ == "__main__":
    main()
