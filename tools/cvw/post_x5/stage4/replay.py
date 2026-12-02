"""Prepare complete-node replay, check Spike twice, measure checked X5 windows."""

import argparse
import csv
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path
from time import monotonic

ROOT = Path(__file__).resolve().parents[4]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
from compiler.build_evidence import digest, open_build
from compiler.replay import make_fixtures
from tools.investigation.build import prepare_sources, build_replay
from tools.investigation.replay import boundaries, check_output, load_profile
from tools.custom_isa import spike_command
from tools.xdwmac8.contract import NAMES
from tools.xpostinc.contract import LOADS, STORES
from tools.cvw.xqmac8 import test as soc_tools
from tools.xqmac8.analysis import classify

WORK = ROOT / "build/experiments/post-x5/stage-4"
INITIAL = [4, 9, 14, 23, 32, 42, 57, 58]


def write(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n")


def read(path):
    return json.loads(path.read_text())


def require(value, reason):
    if not value:
        raise ValueError(reason)


def prepare(label, work, nodes):
    snap, evidence = open_build(WORK / label / "rv64/build.json")
    directory = ROOT / "build/compiler/oracle"
    oracle = directory / Path(read(directory / "latest.json")["capture"]).name
    workload, pack = make_fixtures(
        snap,
        evidence,
        oracle,
        ROOT / "tests/compiler/fixtures/oracle-golden.json",
        [*nodes, 8],
        ["baseline"],
    )
    workload["fixtures"] = [f for f in workload["fixtures"] if f["node"] is not None]
    work.mkdir(parents=True)
    write(
        work / "status.json",
        {"state": "RUNNING", "phase": "build-and-Spike", "nodes": nodes},
    )
    prepare_sources(work, snap, evidence, workload, pack)
    elf = build_replay(work, evidence, "rv64")
    root, entries, ins, config = boundaries(elf, workload)
    (work / "regions.txt").write_text(config)
    commands = []
    for name in ("ordinary", "run1", "run2"):
        cmd = spike_command("X5", "ordinary" if name == "ordinary" else "profile")
        if name != "ordinary":
            cmd += [
                f"--profile-config={work / 'regions.txt'}",
                f"--profile-output={work / name}",
            ]
        cmd += [elf]
        commands.append(list(map(str, cmd)))
        result = subprocess.run(
            cmd, capture_output=True, text=True, check=True, timeout=1800
        )
        (work / (name + ".out")).write_text(result.stdout)
        (work / (name + ".err")).write_text(result.stderr)
        check_output(result.stdout, workload)
        if name != "ordinary":
            load_profile(work / name, workload, root, entries, ins)
    for suffix in ("events.csv", "pcs.csv"):
        require(
            (work / ("run1." + suffix)).read_bytes()
            == (work / ("run2." + suffix)).read_bytes(),
            "Spike repeats differed",
        )
    profile = list(csv.DictReader((work / "run1.events.csv").open()))
    pc_rows = list(csv.DictReader((work / "run1.pcs.csv").open()))
    nm = subprocess.check_output(
        [soc_tools.PREFIX + "nm", "-S", elf], text=True
    ).splitlines()
    sizes = {
        parts[3]: int(parts[1], 16) for line in nm if len(parts := line.split()) == 4
    }
    data = []
    for i, fixture in enumerate(workload["fixtures"]):
        event = profile[2 * i + 1]
        counts = Counter()
        mix = Counter()
        stack = []
        dynamic_sites = []
        for pcrow in pc_rows:
            if int(pcrow["event_id"]) != 2 * i + 1:
                continue
            pc = int(pcrow["pc"], 0)
            instruction = ins[pc]
            count = int(pcrow["count"])
            m = instruction["mnemonic"]
            counts[m] += count
            mix[classify(m)] += count
            if classify(m) in ("load", "store") and "(x2)" in instruction["operands"]:
                stack.append(
                    {
                        "pc": hex(pc),
                        "op": m,
                        "operands": instruction["operands"],
                        "count": count,
                    }
                )
            dynamic_sites.append((pc, instruction["length"]))
        data.append(
            dict(
                node=fixture["node"],
                symbol=fixture["symbol"],
                entry=int(event["entry"], 0),
                returned=int(event["return_pc"], 0),
                instructions=int(event["total"]),
                opcodes={k: counts[k] for k in ["xqmac8", "xrequant", *NAMES]}
                | {
                    "xpostinc_load": sum(counts[k] for k in LOADS),
                    "xpostinc_store": sum(counts[k] for k in STORES),
                },
                loads=mix["load"],
                stores=mix["store"],
                symbol_bytes=sizes[fixture["symbol"]],
                executed_code_bytes=sum(sz for _, sz in dynamic_sites),
                stack_sites=stack,
                logical_macs=fixture["work"]["logical_macs"],
                outputs=fixture["output"]["bytes"],
                input_hashes=[v["sha256"] for v in fixture["inputs"]],
                output_hash=fixture["output"]["sha256"],
            )
        )
    write(
        work / "independent.json",
        dict(
            elf_sha256=digest(elf),
            snapshot_sha256=digest(snap),
            oracle_manifest_sha256=workload["oracle_manifest_sha256"],
            pack_sha256=digest(work / "workspace/replay/fixtures.bin"),
            rows=data,
            commands=commands,
        ),
    )
    write(
        work / "status.json", dict(state="PASS", phase="build-and-Spike", nodes=nodes)
    )


def measure(work, attempt):
    workload = read(work / "workload.json")
    expected = read(work / "independent.json")
    elf = work / "rv64/replay.elf"
    require(digest(elf) == expected["elf_sha256"], "ELF drift")
    soc = WORK / "soc/obj/Vkernel_window_tb"
    require(digest(soc) == read(WORK / "soc/build.json")["sha256"], "simulator drift")
    destination = work / attempt
    destination.mkdir()
    write(destination / "status.json", dict(state="RUNNING"))
    soc_tools.WORK = destination
    image, symbols = soc_tools.image(elf, 64)
    objdump = subprocess.check_output(
        [soc_tools.PREFIX + "objdump", "-d", elf], text=True
    )
    (destination / "disassembly.txt").write_text(objdump)
    mainret = re.findall(r"\bjal\s+[0-9a-f]+ <main>\n\s*([0-9a-f]+):", objdump)
    require(len(mainret) == 1, "ambiguous startup return")
    rows = expected["rows"]
    returns = {r["returned"] for r in rows}
    require(len(returns) == 1, "ambiguous replay return")
    require(
        all(symbols[r["symbol"]] == r["entry"] for r in rows),
        "Spike/symbol PC mismatch",
    )
    table = destination / "windows.txt"
    table.write_text(
        str(len(rows))
        + "\n"
        + "".join(f"{r['entry']:x} {r['returned']:x}\n" for r in rows)
    )
    events = destination / "events.json"
    cmd = [
        soc,
        f"+IMAGE={image}",
        f"+TOHOST={symbols['tohost']:x}",
        f"+RETURN={next(iter(returns)):x}",
        f"+MAIN_ENTRY={symbols['main']:x}",
        f"+MAIN_RETURN={mainret[0]}",
        f"+PROJECT_PROFILE={events}",
        f"+PROJECT_PROFILE_UNITS={table}",
        *[f"+ENTRY{i}={r['entry']:x}" for i, r in enumerate(rows)],
    ]
    start = monotonic()
    with (destination / "rtl.log").open("w") as log:
        subprocess.run(
            cmd, check=True, stdout=log, stderr=subprocess.STDOUT, timeout=7200
        )
    log = (destination / "rtl.log").read_text()
    checks = [
        line
        for line in log.splitlines()
        if line.startswith('{"fixture":') or line == "compiler replay: PASS"
    ]
    check_output("\n".join(checks), workload)
    require("RTL_EXIT_PASS" in log, "missing clean exit")
    counters = read(events)
    require(
        counters["geometry"]
        == dict(
            i_ways=4,
            i_sets=64,
            i_line_bytes=64,
            d_ways=4,
            d_sets=64,
            d_line_bytes=64,
            ahb_bits=64,
            ram_bytes=2**27,
            ram_base=2**31,
            ram_latency=0,
            bpred=1,
        ),
        "geometry drift",
    )
    windows = re.findall(
        r"^WINDOW slot=(\d+) cycles=(\d+) instructions=(\d+) qmac=(\d+) requant=(\d+)$",
        log,
        re.M,
    )
    custom = re.findall(
        r"^CUSTOM slot=(\d+) postload=(\d+) poststore=(\d+) bank=([0-9 ]+)$", log, re.M
    )
    for i, (r, w, c, e) in enumerate(
        zip(rows, windows, custom, counters["units"], strict=True)
    ):
        slot, cycles, instructions, qmac, requant = map(int, w)
        ix, pl, ps = map(int, c[:3])
        bank = dict(zip(NAMES, map(int, c[3].split()), strict=True))
        actual = bank | dict(
            xqmac8=qmac, xrequant=requant, xpostinc_load=pl, xpostinc_store=ps
        )
        require(
            (slot, ix, instructions, actual) == (i, i, r["instructions"], r["opcodes"]),
            "Spike/RTL counts differ",
        )
        require(
            cycles == e["cycles"]
            and instructions == e["instructions"]
            and qmac == e["xqmac8"]
            and requant == e["xrequant"],
            "independent monitor mismatch",
        )
        require(
            sum(v for k, v in e.items() if k.startswith("no_retire_"))
            + e["retire_busy"]
            == cycles,
            "partition mismatch",
        )
    write(
        destination / "receipt.json",
        dict(
            state="PASS",
            elf_sha256=digest(elf),
            simulator_sha256=digest(soc),
            windows_sha256=digest(table),
            independent_sha256=digest(work / "independent.json"),
            events_sha256=digest(events),
            log_sha256=digest(destination / "rtl.log"),
            wall_seconds=monotonic() - start,
            command=list(map(str, cmd)),
            nodes=[r["node"] for r in rows],
        ),
    )
    write(destination / "status.json", dict(state="PASS"))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=["prepare", "measure"])
    p.add_argument("tile")
    p.add_argument("--batch", default="initial-a01")
    p.add_argument("--attempt", default="rtl-a01")
    p.add_argument("--nodes", nargs="+", type=int, default=INITIAL)
    args = p.parse_args()
    work = WORK / args.tile / args.batch
    try:
        if args.action == "prepare":
            prepare(args.tile, work, args.nodes)
        else:
            measure(work, args.attempt)
    except Exception as err:
        status = work if args.action == "prepare" else work / args.attempt
        if status.is_dir() and not isinstance(err, FileExistsError):
            write(status / "status.json", dict(state="FAIL", reason=str(err)))
        raise
