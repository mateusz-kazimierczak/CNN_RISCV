"""Bind trace-analysis rows to the uninstrumented full inference."""

import gzip
from hashlib import sha256
import shutil

from .screen import HIST, WORK, replay

SOURCE = WORK / "traces"
OUT = HIST / "stage-11/trace"
DETAIL = (36, 37, 58)


def seal():
    base = HIST / "stage-6/full-rtl/layer-a01/runs"
    run = replay.read(SOURCE / "run.json")
    reference = replay.read(base / "run.json")
    events = replay.read(SOURCE / "events.json")
    summary = replay.read(SOURCE / "analysis.json")
    compressed = SOURCE / "events.json.trace.gz"
    with compressed.open("rb") as stream:
        digest = sha256()
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    replay.require(
        digest.hexdigest() == (SOURCE / "fetch.sha256").read_text().strip()
        and replay.digest(SOURCE / "events.json") == run["events_sha256"]
        == reference["events_sha256"] == replay.digest(base / "events.json")
        and run["elf_sha256"] == reference["elf_sha256"]
        and replay.digest(SOURCE / "output.bin") == run["output_sha256"]
        == reference["output_sha256"],
        "instrumentation perturbed the full workload",
    )
    for index, actual in enumerate(events["units"]):
        window = summary["windows"][str(index)]
        recorded = window["observed_counts"]
        replay.require(recorded.get("model_disagreements", 0) == 0, "PLRU model divergence")
        replay.require(window["total_window_accesses"] == (
            actual["d_read_accesses"] + actual["d_write_accesses"]
        ), "cache observer access mismatch")
        if window["complete"]:
            replay.require(recorded.get("observed_misses", 0) == (
                actual["d_read_fills"] + actual["d_write_fills"] + actual["d_unclassified_fills"]
            ), "cache observer fill mismatch")
    replay.require(all(summary["windows"][str(n)]["complete"] for n in DETAIL),
                   "detailed window truncated")
    OUT.mkdir(parents=True, exist_ok=True)
    for name in ("analysis.json", "regions.json", "run.json", "events.json", "build.json",
                 "integration.json", "metrics.json", "output.bin", "custom-metrics.json",
                 "bank-metrics.json", "simulation.log"):
        shutil.copyfile(SOURCE / name, OUT / name)
    excerpt = OUT / "trace-control-prefix.txt.gz"
    with gzip.open(compressed, "rb") as stream, excerpt.open("wb") as dest:
        with gzip.GzipFile(filename="", mode="wb", fileobj=dest, mtime=0) as zipper:
            for _ in range(18000):
                zipper.write(stream.readline())
    replay.write(OUT / "trace_manifest.json", {
        "status": "PASS", "trace_sha256": digest.hexdigest(),
        "trace_bytes_gzip": compressed.stat().st_size,
        "remote_trace": "/home/mat/code/arch_project-post-x5-s11-a03/"
                        "attempts/layer-16k-trace-a01/runs/events.json.trace.gz",
        "windows": len(summary["windows"]), "detailed_windows": list(DETAIL),
        "modeled_accesses": sum(w["observed_counts"].get("accesses", 0)
                                for w in summary["windows"].values()),
        "model_disagreements": 0, "events_sha256": run["events_sha256"],
        "elf_sha256": run["elf_sha256"],
    })


if __name__ == "__main__":
    seal()
