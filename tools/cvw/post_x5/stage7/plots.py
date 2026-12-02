"""Create standalone sensitivity figures from the accepted nominal runs."""

import csv
import os
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from collect import OUT, COHORTS

LABELS = [
    "B1 · 16 KiB",
    "Original X5 · 16 KiB",
    "Mixed X5 · 16 KiB",
    "Mixed X5 · 64 KiB",
]
COLORS = ["#47485f", "#b8522c", "#168778", "#3979b1"]


def load(file):
    with (OUT / file).open() as f:
        return list(csv.DictReader(f))


def export(fig, basename):
    for ext in ["pdf", "svg", "png"]:
        path = OUT / (basename + "." + ext)
        fig.savefig(path, dpi=160, bbox_inches="tight")
        if ext == "svg":
            path.write_text(
                "\n".join(line.rstrip() for line in path.read_text().splitlines())
                + "\n"
            )
    plt.close(fig)


def plot():
    os.environ.setdefault("SOURCE_DATE_EPOCH", "1796204386")
    raw = [r for r in load("memory_latency_sweep.csv") if r["status"] == "PASS"]
    series = [
        [r for r in raw if r["policy"] == policy and int(r["dcache_kib"]) == cap]
        for policy, cap in COHORTS
    ]
    plt.rcParams.update(
        {
            "font.size": 9,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "svg.fonttype": "none",
            "svg.hashsalt": "post-x5-stage7-f189906",
            "pdf.fonttype": 42,
            "font.family": "DejaVu Sans",
        }
    )

    def curve(ax, key, scale=1, omit_b1=False):
        for i, rows in enumerate(series):
            if omit_b1 and i == 0:
                continue
            points = [r for r in rows if r.get(key)]
            ax.plot(
                [int(r["extra_ram_wait_cycles"]) for r in points],
                [float(r[key]) / scale for r in points],
                color=COLORS[i],
                marker=["o", "s", "D", "^"][i],
                linestyle=["-", "--", "-", "-."][i],
                linewidth=2,
                label=LABELS[i],
            )
        ax.set_xticks([0, 5, 10, 20])
        ax.set_xlabel("Additional wait cycles per RAM beat")
        ax.grid(axis="y", color="#dedede", linewidth=0.6)
        ax.set_axisbelow(True)

    fig, axes = plt.subplots(1, 2, figsize=(9.5, 3.6), layout="constrained")
    for ax, key, div, title in zip(
        axes,
        ["cycles", "slowdown_vs_zero"],
        [1e6, 1],
        ["Invocation cycles (millions)", "Slowdown from the same ELF at zero delay"],
    ):
        curve(ax, key, div)
        ax.set_title(title, loc="left", weight="bold", fontsize=10)
    axes[0].legend(frameon=False)
    export(fig, "latency-cycles-and-slowdown")
    fig, ax = plt.subplots(figsize=(6.2, 3.5), layout="constrained")
    curve(ax, "speedup_vs_b1_same_delay", omit_b1=True)
    ax.set_ylabel("B1 cycles / candidate cycles")
    ax.legend(frameon=False)
    export(fig, "same-latency-speedup")
    fig, axes = plt.subplots(2, 3, figsize=(12, 6), layout="constrained")
    for ax, key, title in zip(
        axes.flat,
        [
            "ram_wait_edges",
            "d_cache_wait",
            "ifu_wait",
            "load_use",
            "d_fills",
            "ahb_read_beats",
        ],
        [
            "RAM data-phase wait edges",
            "D-cache blocking edges",
            "Instruction-fetch wait edges",
            "Load-use interlocks",
            "D-cache line installations",
            "Accepted AHB read beats",
        ],
    ):
        curve(ax, key, 1e6)
        ax.set_title(title + " (millions)", loc="left", weight="bold", fontsize=10)
    axes[0, 0].legend(frameon=False, fontsize=7)
    export(fig, "latency-counters")
    fig, axes = plt.subplots(1, 3, figsize=(11, 3.5), layout="constrained")
    for ax, key, title, scale in zip(
        axes,
        ["ahb_read_bytes", "actual_write_strobe_bytes", "d_writebacks"],
        [
            "Nominal read traffic (MiB)",
            "Completed write strobes (MiB)",
            "Dirty writebacks (millions)",
        ],
        [2**20, 2**20, 1e6],
    ):
        curve(ax, key, scale)
        ax.set_title(title, loc="left", weight="bold", fontsize=10)
    axes[0].legend(frameon=False, fontsize=7)
    export(fig, "latency-traffic")
    families = load("memory_latency_families.csv")
    order = [
        "pointwise",
        "depthwise",
        "stem",
        "boundary",
        "add",
        "mean",
        "fully_connected",
        "softmax",
        "invocation residual",
    ]
    names = {r["family"] for r in families}
    order = [f for f in order if f in names] + sorted(names - set(order))
    fig, axes = plt.subplots(2, 2, figsize=(10, 7), layout="constrained", sharex=True)
    for i, ((policy, cap), ax) in enumerate(zip(COHORTS, axes.flat)):
        for j, f in enumerate(order):
            pts = [
                r
                for r in families
                if r["policy"] == policy
                and int(r["dcache_kib"]) == cap
                and r["family"] == f
            ]
            if pts:
                ax.plot(
                    [int(r["extra_ram_wait_cycles"]) for r in pts],
                    [float(r["slowdown_vs_zero"]) for r in pts],
                    marker=["o", "s", "D", "^", "v", "x", "+", "<", ">"][j % 9],
                    markersize=3,
                    linewidth=1.6,
                    label=f,
                    color=plt.cm.tab10(j % 10),
                )
        ax.set_title(LABELS[i], loc="left", fontsize=10, weight="bold")
        ax.set_xticks([0, 5, 10, 20])
        ax.set_ylabel("Cycles / family’s zero-delay cycles")
        ax.grid(axis="y", alpha=0.25)
        if i > 1:
            ax.set_xlabel("Additional wait cycles per RAM beat")
    handles, labels = axes[0, 0].get_legend_handles_labels()
    fig.legend(
        handles, labels, loc="outside lower center", ncol=5, frameon=False, fontsize=8
    )
    export(fig, "operator-family-slowdown")


if __name__ == "__main__":
    plot()
