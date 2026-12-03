"""Plot scheduled inference latency and measured throughput per unit area."""

import csv

import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt

from tools.cvw.post_x5.integration_5_8.baselines import EVIDENCE

OUT = EVIDENCE / "stage-9"
COLORS = {8: "#256d71", 16: "#354e91", 32: "#b1602f", 64: "#84516c"}


def main():
    with (OUT / "scheduled_cache_matrix.csv").open() as source:
        rows = list(csv.DictReader(source))
    plt.rcParams.update({"font.size": 10, "pdf.fonttype": 42,
                        "svg.fonttype": "none", "svg.hashsalt": "scheduled-cache-stage9"})
    fig, (timing, area) = plt.subplots(1, 2, figsize=(9, 3.65), layout="constrained")
    for capacity, color in COLORS.items():
        samples = [row for row in rows if int(row["dcache_kib"]) == capacity]
        x = [int(row["added_wait_cycles"]) for row in samples]
        timing.plot(x, [int(row["cycles"]) / 1e6 for row in samples],
                    marker="o", color=color, label=f"{capacity} KiB")
        qualified = [row for row in samples if row["qualified_area"]]
        if qualified:
            area.plot([int(row["added_wait_cycles"]) for row in qualified],
                      [float(row["throughput_per_area_vs_scheduled_16k"])
                       for row in qualified], marker="o", color=color,
                      label=f"{capacity} KiB")
    timing.set_title("Scheduled inference at fixed ELF", loc="left")
    timing.set_ylabel("Full inference (million RTL cycles)")
    area.set_title("Qualified 25 ns area efficiency", loc="left")
    area.set_ylabel("Throughput per area vs 16 KiB")
    for axis in (timing, area):
        axis.set_xlabel("Additional RAM wait cycles per beat")
        axis.set_xticks([0, 5, 10, 20])
        axis.spines[["top", "right"]].set_visible(False)
        axis.grid(axis="y", color="#d9dce0")
        axis.set_axisbelow(True)
        axis.legend(frameon=False)
    for suffix, metadata in (
        ("pdf", {"CreationDate": None, "ModDate": None}),
        ("svg", {"Date": None}),
        ("png", {}),
    ):
        fig.savefig(OUT / f"scheduled-cache-matrix.{suffix}", dpi=180, metadata=metadata)


if __name__ == "__main__":
    main()
