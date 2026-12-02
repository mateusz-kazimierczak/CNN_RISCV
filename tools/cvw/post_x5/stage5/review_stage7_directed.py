"""Independent Stage 5 review of frozen Stage 7 AHB fixtures (no author checker imported)."""

import argparse
import csv
import gzip
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument(
    "snapshot", type=Path, help="root of a Stage 7 checkout or unpacked frozen Git archive"
)
root = p.parse_args().snapshot / "results/experiments/post-x5/stage-7"


def read(p):
    return json.loads(p.read_text())


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


data = {}
transfers = Counter()
ntotal = 0
for core, k in [("B1", 16), ("X5", 16), ("X5", 64)]:
    for case in ["cache-cold", "cache-warm", "cache-independent", "eviction"]:
        control = None
        for delay in [0, 5, 10, 20]:
            config = f"{core}-k{k}-l{delay}"
            folder = root / "fixtures" / config / case
            meta = read(folder / "fixture.json")
            events = read(folder / "events.json")["total"]
            source = (
                root
                / "fixture_sources"
                / ((f"eviction-k{k}" if case == "eviction" else case) + ".S")
            )
            assert meta["source_sha256"] == sha(source)
            assert (folder / "output.bin").read_bytes() == bytes(
                (i ^ 90) & 255 for i in range(1000)
            )
            assert meta["output_sha256"] == sha(folder / "output.bin") and meta[
                "events_sha256"
            ] == sha(folder / "events.json")
            raw = gzip.decompress((folder / "beats.csv.gz").read_bytes())
            assert hashlib.sha256(raw).hexdigest() == meta["trace_sha256"]
            beats = list(csv.DictReader(raw.decode().splitlines()))
            last_end = -1
            last_write = False
            signature = []
            dirty_after = {}
            hist = Counter()
            for index, b in enumerate(beats):
                start, end = int(b["accept"]), int(b["complete"])
                a = int(b["address"], 16)
                write = bool(int(b["write"]))
                value = int(b["value"], 16)
                hazard = start == last_end and last_write and not write
                assert start >= last_end and (end - start) == 1 + max(delay, int(hazard))
                hist[end - start - 1] += 1
                assert int(b["hburst"]) == 5 and int(b["hsize"]) == 3
                if not index % 8:
                    base = a
                    direction = write
                    assert a % 64 == 0 and int(b["htrans"]) == 2
                else:
                    assert int(b["htrans"]) == 3
                assert a == base + 8 * (index % 8) and direction == write
                if write:
                    assert int(b["strobe"], 16) == 255
                    dirty_after[a] = value
                elif a in dirty_after:
                    assert value == dirty_after[a], (case, config, a, value, dirty_after[a])
                signature.append(
                    (
                        a,
                        write,
                        value,
                        int(b["hsize"]),
                        int(b["hburst"]),
                        int(b["htrans"]),
                        int(b["strobe"], 16) if write else None,
                    )
                )
                last_end = end
                last_write = write
            assert len(beats) % 8 == 0
            assert dict(hist) == {int(k): v for k, v in meta["wait_histogram"].items()}
            if delay == 0:
                control = (signature, meta["elf_sha256"], sha(source), events["instructions"])
            assert (signature, meta["elf_sha256"], sha(source), events["instructions"]) == control
            log = (folder / "simulation.log").read_text()
            assert (
                log.count("SUCCESS! All tests ran without failures.") == 1
                and "Unexpected trap pc=" not in log
            )
            assert re.search(r"PROJECT saved 1000 output bytes at", log)
            wait, strobe = map(
                int,
                re.search(
                    r"STAGE7 RAM wait_edges=(\d+) committed_write_strobe_bytes=(\d+)", log
                ).groups(),
            )
            assert strobe == 8 * events["ahb_write_beats"]
            data[(core, k, case, delay)] = {
                "cycles": events["cycles"],
                "read": events["ahb_read_beats"],
                "write": events["ahb_write_beats"],
                "fills": events["d_read_fills"],
                "load_use": events["load_use"],
                "wait": wait,
            }
            if delay:
                assert wait == delay * (events["ahb_read_beats"] + events["ahb_write_beats"])
            ntotal += len(beats)
            transfers.update(
                {"reads": sum(not x[1] for x in signature), "writes": sum(x[1] for x in signature)}
            )
    for d in [0, 5, 10, 20]:
        c, w, i = [
            data[core, k, case, d] for case in ["cache-cold", "cache-warm", "cache-independent"]
        ]
        assert c["read"] - w["read"] == 8 and c["fills"] - w["fills"] == 1
        assert c["cycles"] - w["cycles"] == 10 + 8 * d
        assert c["load_use"] - i["load_use"] == 1 and c["cycles"] - i["cycles"] == 1
print(
    json.dumps(
        dict(
            frozen_commit="531baade29352ec386278351e8c849860752bd6d",
            status="PASS",
            fixtures=len(data),
            beats=ntotal,
            reads=transfers["reads"],
            writes=transfers["writes"],
            tested_invoke_wait_equals_delay_times_beats_at_nonzero=True,
            cold_warm_cycle_difference="10 + 8 * delay",
            dependent_independent_cycle_difference=1,
        ),
        indent=2,
    )
)
