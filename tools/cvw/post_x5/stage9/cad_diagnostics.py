"""Classify the archived 64 KiB electrical failure using its bound DC reports."""

import argparse
from collections import Counter
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import re


NET = re.compile(r"^    Net: (.+)\n", re.MULTILINE)
VIOLATION = re.compile(
    r"^    (max_capacitance|max_transition) +([\d.]+)\s*\n"
    r"  - [^\n]+? +([\d.]+)\s*\n"
    r"  -+\s*\n    Slack +(-[\d.]+) +\(VIOLATED\)",
    re.MULTILINE,
)


def classify(net):
    if "bus.dcache.dcache/" in net:
        if "CacheDataMem" in net:
            return "D-cache data array"
        if "CacheTagMem" in net:
            return "D-cache tag array"
        return "Other D-cache"
    return net.split("/")[1].split(".")[0] if net.count("/") > 1 else "Core-level nets"


def analyze(raw, expected):
    reports = raw.decode()
    locations = list(NET.finditer(reports))
    rows = {}
    for i, location in enumerate(locations):
        end = locations[i + 1].start() if i + 1 < len(locations) else len(reports)
        net = location.group(1)
        for rule, limit, observed, slack in VIOLATION.findall(
            reports, location.end(), end
        ):
            key = rule, net
            if key in rows:
                raise ValueError(f"duplicate electrical violation {key}")
            rows[key] = (limit, observed, slack)
    if Counter(rule for rule, _ in rows) != expected:
        raise ValueError("electrical violation counts differ from the independent audit")
    result = {}
    for rule in sorted(expected):
        affected = {net: values for (kind, net), values in rows.items() if kind == rule}
        worst = min(affected.values(), key=lambda values: Decimal(values[2]))
        tied = sorted(net for net, values in affected.items() if values == worst)
        result[rule] = {
            "violations": len(affected),
            "hierarchy_groups": dict(sorted(Counter(map(classify, affected)).items())),
            "worst": {
                "limit": worst[0], "observed": worst[1], "slack": worst[2],
                "net_count": len(tied), "example": tied[0],
            },
        }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path)
    parser.add_argument("fetched_job", type=Path)
    args = parser.parse_args()
    receipt = json.loads(args.receipt.read_text())
    result = {"job_id": receipt["job_id"], "status": receipt["status"]}
    for stage, name in (
        ("before_cleanup", "reports/constraints_before_cleanup.rpt"),
        ("after_cleanup", "reports/constraints.rpt"),
    ):
        raw = (args.fetched_job / name).read_bytes()
        digest = sha256(raw).hexdigest()
        if digest != receipt["files_sha256"][name]:
            raise ValueError(f"archived SHA-256 mismatch for {name}")
        result[stage] = {
            "source_sha256": digest,
            **analyze(raw, receipt[f"violations_{stage}"]),
        }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
