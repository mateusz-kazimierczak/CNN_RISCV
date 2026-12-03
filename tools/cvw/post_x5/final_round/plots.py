"""Render final matched latency and area-efficiency comparisons."""

import csv

import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt

from .collect import OUT


def main():
    with (OUT / "combined_cache_matrix.csv").open() as stream:
        rows = list(csv.DictReader(stream))
    plt.rcParams.update({"font.size": 10, "pdf.fonttype": 42, "svg.fonttype": "none",
                        "svg.hashsalt": "final-combined-x5"})
    fig, (cycles, efficiency) = plt.subplots(1, 2, figsize=(8.9, 3.65), layout="constrained")
    for capacity, color in ((8, "#22796d"), (16, "#345587")):
        points = sorted((r for r in rows if int(r["dcache_kib"]) == capacity),
                        key=lambda r: int(r["added_wait"]))
        x = [int(r["added_wait"]) for r in points]
        for key, linestyle in (("reference_scheduled_cycles", "--"), ("final_cycles", "-")):
            cycles.plot(x, [int(r[key])/1e6 for r in points], color=color,
                        marker="o", linestyle=linestyle,
                        label=f"{capacity} KiB {'control' if linestyle == '--' else 'combined'}")
        efficiency.plot(x, [float(r["efficiency_vs_final_16k"]) for r in points],
                        color=color, marker="o", label=f"{capacity} KiB")
    cycles.set_title("Matched full inference", loc="left")
    cycles.set_ylabel("Million RTL cycles")
    efficiency.set_title("Combined policy at 25 ns", loc="left")
    efficiency.set_ylabel("Throughput per area vs 16 KiB")
    for axis in (cycles, efficiency):
        axis.set_xticks((0, 20))
        axis.set_xlabel("Added RAM wait cycles per beat")
        axis.spines[["top", "right"]].set_visible(False)
        axis.grid(axis="y", color="#d9dce0")
        axis.set_axisbelow(True)
        axis.legend(frameon=False, fontsize=8)
    for suffix, metadata in (
        ("pdf", {"CreationDate": None, "ModDate": None}),
        ("svg", {"Date": None}),
        ("png", {}),
    ):
        fig.savefig(OUT / f"combined-cache-area.{suffix}", dpi=180, metadata=metadata)


if __name__ == "__main__":
    main()
