"""Render the accepted Stage 6 data as standalone vector and raster figures."""

import csv

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from study import NODES, RESULTS

plt.rcParams.update(
    {
        "figure.dpi": 120,
        "savefig.dpi": 180,
        "font.size": 9,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "svg.fonttype": "none",
        "pdf.fonttype": 42,
        "svg.hashsalt": "stage6",
    }
)
COLORS = {
    "S0": "#506575",
    "S1": "#4994a6",
    "S2": "#6475bb",
    "S3": "#cf7845",
    "S4": "#00745f",
    "layer": "#a44764",
}
M = 1e6


def rows(name):
    with (RESULTS / name).open() as stream:
        return list(csv.DictReader(stream))


def save(fig, name):
    target = RESULTS / "figures"
    target.mkdir(exist_ok=True)
    fig.tight_layout()
    for ext in ("pdf", "svg", "png"):
        meta = (
            {"CreationDate": None, "ModDate": None}
            if ext == "pdf"
            else {"Date": None} if ext == "svg" else {}
        )
        output = target / f"{name}.{ext}"
        fig.savefig(output, bbox_inches="tight", metadata=meta)
        if ext == "svg":
            output.write_text(
                "\n".join(line.rstrip() for line in output.read_text().splitlines())
                + "\n"
            )
    plt.close(fig)


def main():
    rr = [r for r in rows("schedule_replay.csv") if int(r["node"]) in NODES]
    probe = [r for r in rr if r["batch"] == "screen"]
    schedules = sorted({r["schedule"] for r in probe})
    fig, ax = plt.subplots(figsize=(6.5, 3.5))
    for s in schedules:
        subset = [r for r in probe if r["schedule"] == s]
        x = sum(int(r["load_use"]) for r in subset) / M
        y = sum(int(r["cycles"]) for r in subset) / M
        ax.scatter(x, y, c=COLORS[s], s=60)
        ax.annotate(s, (x, y), xytext=(6, 4), textcoords="offset points")
    ax.set(
        xlabel="Load-use interlocks (millions)",
        ylabel="Complete-node cycles (millions)",
        title="13 pointwise operators · matched replay order and inputs",
    )
    ax.margins(0.12)
    save(fig, "screen-interlocks-cycles")

    fig, ax = plt.subplots(figsize=(7, 3.4))
    for s in schedules:
        subset = [r for r in probe if r["schedule"] == s]
        xb = sum(int(r["executed_code_bytes"]) for r in subset) / 1024
        yb = sum(int(r["stack_loads"]) + int(r["stack_stores"]) for r in subset) / 1000
        ax.scatter(xb, yb, s=60, c=COLORS[s])
        ax.annotate(s, (xb, yb), xytext=(5, 3), textcoords="offset points")
    ax.set(
        xlabel="Sum of per-window executed instruction footprints (KiB)",
        ylabel="Dynamic stack accesses (thousands)",
        title="Code footprint and stack traffic · 13 replay windows",
    )
    ax.margins(0.12)
    save(fig, "screen-stack-code")

    full = rows("full_model_comparison.csv")
    full = [r for r in full if "repeat" not in r["attempt"]]
    best = min(full, key=lambda r: int(r["cycles"]))["schedule"]
    fig, ax = plt.subplots(figsize=(6.5, 3.4))
    for i, r in enumerate(full):
        v = int(r["cycles"]) / M
        ax.barh(i, v, color=COLORS[r["schedule"]])
        ax.text(v + 0.7, i, f"{v:.3f}", va="center")
    ax.set(
        yticks=range(len(full)),
        yticklabels=[
            "Per-node" if r["schedule"] == "layer" else r["schedule"] for r in full
        ],
        xlabel="Full-invocation cycles (millions)",
        xlim=(0, max(int(r["cycles"]) for r in full) / M * 1.14),
        title="Measured inference · fixed 16 KiB D-cache, zero additional wait",
    )
    ax.invert_yaxis()
    save(fig, "full-inference")

    unit = rows("full_model_operator_counters.csv")

    def mapping(s):
        return {
            int(r["node"]): int(r["cycles"])
            for r in unit
            if r["schedule"] == s and "repeat" not in r["attempt"]
        }

    ref, winner = mapping("S0"), mapping(best)
    fig, ax = plt.subplots(figsize=(9, 3.2))
    delta = [(ref[n] - winner[n]) / 1000 for n in NODES]
    ax.bar(
        range(len(delta)),
        delta,
        color=[COLORS[best] if n >= 0 else "#b65547" for n in delta],
    )
    ax.axhline(0, c="#394247", lw=0.7)
    ax.set(
        xticks=range(len(delta)),
        xticklabels=NODES,
        ylabel="Full-run cycles saved (thousands)",
        xlabel="Pointwise node",
        title=f"{'Per-node scheduling' if best == 'layer' else best} versus frozen mixed · full-invocation operator windows",
    )
    ax.tick_params(axis="x", labelsize=7)
    save(fig, "pointwise-cycle-savings")

    issued = rows("linked_schedule.csv")
    sequence = ["S0", "S4"] if "S4" in schedules else ["S0", schedules[-1]]
    fig, axes = plt.subplots(len(sequence), 1, figsize=(9.8, 2.8), sharex=True)
    for ax, s in zip(axes, sequence):
        stream = [r for r in issued if r["configuration"] == s and r["node"] == "4"]
        for j, r in enumerate(stream):
            op = r["mnemonic"]
            kind = (
                "MAC"
                if op == "xqmac8"
                else (
                    "PI"
                    if op == "xldpi"
                    else "LD" if op in ("ld", "c.ld", "c.ldsp") else op
                )
            )
            ax.barh(
                0,
                0.9,
                left=j,
                height=0.52,
                color={"MAC": "#216e63", "PI": "#b15f2c", "LD": "#537daa"}.get(
                    kind, "#737373"
                ),
            )
            ax.text(
                j + 0.45, 0, kind, ha="center", va="center", fontsize=8, color="white"
            )
        ax.set(yticks=[0], yticklabels=[s], ylim=(-0.45, 0.65))
        for spine in ax.spines.values():
            spine.set_visible(False)
        ax.text(
            0,
            0.92,
            stream[0]["pc"] + " to " + stream[-1]["pc"],
            transform=ax.transAxes,
            fontsize=7,
        )
    axes[-1].set_xlabel(
        "Linked instruction order · PI = post-increment load, LD = load, MAC = Xqmac8"
    )
    axes[0].set_title("Node 4 · hottest complete reduction group")
    save(fig, "issued-schedule")


if __name__ == "__main__":
    main()
