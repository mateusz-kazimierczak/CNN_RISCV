"""After the primary queue, check all twelve cells for additional near-tie repeats."""

import argparse
import json
import os
from pathlib import Path
import sys

from worker import CONTROL, check, measure, read


def main(project):
    hardware = project / "hardware"
    os.chdir(hardware)
    sys.path.insert(0, str(hardware))
    rows = {}
    for kib in (8, 16, 32, 64):
        for tile in CONTROL:
            if tile == "2x4":
                path = project / "refs/stage-2/receipts" / f"X5-d{kib}k-w4-l64/runs/run.json"
            elif kib == 16 and tile == "4x2":
                path = project / "refs/stage-4/full-rtl/global-wsl-a01/runs/run.json"
            else:
                attempt = project / "attempts" / f"{tile}-{kib}-a01"
                check(read(attempt / "status.json")["status"] == "PASS", "primary queue incomplete")
                path = attempt / "runs/run.json"
            r = read(path)
            check(r["status"] == "PASS", "matrix cell not accepted")
            rows[kib, tile] = (int(r["metrics"]["cycles"]), r["events_sha256"])
    best = min(c for c, _ in rows.values())
    accepted = []
    for (kib, tile), (cycles, event_hash) in rows.items():
        if cycles * 1000 > best * 1005:
            continue
        label = f"{tile}-{kib}-repeat-a01"
        folder = project / "attempts" / label
        if not folder.exists():
            measure(project, kib, tile, label)
        repeat = read(folder / "status.json")
        check(repeat["status"] == "PASS" and repeat["events_sha256"] == event_hash, "repeat failed")
        accepted.append(label)
    print(json.dumps(dict(cells=len(rows), fastest_cycles=best, required_repeats=accepted)))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("project", type=Path)
    main(p.parse_args().project.resolve())
