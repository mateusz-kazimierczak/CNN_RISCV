"""Measure the real RAM address/data handshake at each elaborated latency."""

import argparse
import csv
import os
from pathlib import Path
import subprocess
import shutil
from collections import Counter
from build import A1, A2, S1, digest, read, require, save


def run_fixture(project, hardware, label, source, expected, out):
    out.mkdir(parents=True, exist_ok=False)
    overlay = hardware / "overlay"
    implementation = read(hardware / "build.json")
    config = read(overlay / "integration.json")["configuration"]
    elf = out / "fixture.elf"
    checked = lambda args: subprocess.run(
        args, check=True, capture_output=True, text=True
    )
    if implementation["delay"] == 0:
        checked(
            [
                "riscv64-unknown-elf-as",
                "-march=rv64imc",
                "-mabi=lp64",
                source,
                "-o",
                out / "fixture.o",
            ]
        )
        checked(
            [
                "riscv64-unknown-elf-ld",
                "-T",
                S1 / "tflm/platform/rv64imc/link.ld",
                out / "fixture.o",
                "-o",
                elf,
            ]
        )
    else:
        zero = out.parents[1] / (hardware.name.rsplit("-l", 1)[0] + "-l0") / label
        require(
            digest(source) == read(zero / "fixture.json")["source_sha256"],
            "fixture source changed",
        )
        shutil.copyfile(zero / "fixture.elf", elf)
    env = dict(os.environ, WALLY=str(overlay), RISCV=str(project / ".deps"), JOBS="4")
    env["PATH"] = (
        str(project / ".deps/verilator/bin")
        + ":"
        + str(overlay / "bin")
        + ":"
        + env["PATH"]
    )
    for args in [
        ["python3", overlay / "bin/elf2hex", elf, str(elf) + ".memfile"],
        ["bash", overlay / "bin/extractFunctionRadix.sh", elf, str(elf) + ".objdump"],
    ]:
        subprocess.run(args, env=env, check=True, capture_output=True)
    syms = {
        r[2]: r[0]
        for line in checked(["riscv64-unknown-elf-nm", elf]).stdout.splitlines()
        if len(r := line.split()) == 3
    }
    opts = [
        f"+PROJECT_ENTRY={syms['smoke_invoke']}",
        f"+PROJECT_RETURN={syms['smoke_return']}",
        f"+PROJECT_OUTPUT_POINTER_PC={syms['smoke_output_pointer_load']}",
        f"+PROJECT_EXPECTED={expected}",
        "+PROJECT_MAX_CYCLES=500000",
        f"+PROJECT_METRICS={out}/metrics.json",
        f"+PROJECT_OUTPUT_FILE={out}/output.bin",
        f"+PROJECT_PROFILE={out}/events.json",
        f"+STAGE7_TRACE={out}/beats.csv",
    ]
    if implementation["core"] == "X5":
        opts += [
            f"+PROJECT_CUSTOM_METRICS={out}/custom.json",
            "+PROJECT_BANK",
            f"+PROJECT_BANK_METRICS={out}/bank.json",
        ]
        opts += [
            f"+PROJECT_EXPECTED_{name}=0"
            for name in [
                "xdwmac8",
                *(f"xdwset{i}" for i in range(4)),
                *(f"xdwget{i}" for i in range(4)),
            ]
        ]
    command = [
        "python3",
        str(overlay / "bin/wsim"),
        config,
        str(elf),
        "--sim",
        "verilator",
        "--name",
        "stage7-" + label,
        "--args",
        " ".join(opts),
    ]
    with (out / "simulation.log").open("w") as log:
        subprocess.run(
            command,
            check=True,
            env=env,
            stdout=log,
            stderr=subprocess.STDOUT,
            timeout=600,
        )
    require(
        "SUCCESS! All tests ran without failures."
        in (out / "simulation.log").read_text()
        and (out / "output.bin").read_bytes()
        == bytes((i ^ 0x5A) & 255 for i in range(1000)),
        "fixture target exit / coherent output",
    )
    delay = implementation["delay"]
    events = read(out / "events.json")
    require(
        events["geometry"]["ram_latency"] == delay
        and events["total"]["instructions"] == expected,
        "fixture geometry / retirements",
    )
    rows = list(csv.DictReader((out / "beats.csv").open()))
    require(
        rows and all(int(r["complete"]) > int(r["accept"]) for r in rows),
        "invalid data-phase completion",
    )
    # The single-port RAM may insert one extra edge on an immediate read after write at L=0.
    observed = Counter(int(r["complete"]) - int(r["accept"]) - 1 for r in rows)
    for i, r in enumerate(rows):
        wait = int(r["complete"]) - int(r["accept"]) - 1
        turnaround = (
            i > 0
            and rows[i - 1]["write"] == "1"
            and r["write"] == "0"
            and rows[i - 1]["complete"] == r["accept"]
        )
        require(
            wait == max(delay, int(turnaround)),
            f"unexpected beat {i} wait {wait} at L={delay} ({turnaround})",
        )
        if i:
            require(
                int(r["accept"]) >= int(rows[i - 1]["complete"]),
                "overlapping RAM data phases",
            )
    # Check address phase sequence for every complete INCR8 burst.
    bursts = []
    for row in rows:
        if row["htrans"] == "2":
            bursts.append([row])
        else:
            require(row["htrans"] == "3" and bursts, "unexpected AHB transfer type")
            bursts[-1].append(row)
    for burst in bursts[:-1]:
        require(
            burst[0]["hburst"] == "5" and len(burst) == 8,
            "incomplete or unexpected RAM burst",
        )
        first = int(burst[0]["address"], 16)
        require(
            first % 64 == 0
            and all(
                int(r["address"], 16) == first + 8 * i
                and r["write"] == burst[0]["write"]
                and r["hsize"] == "3"
                for i, r in enumerate(burst)
            ),
            "RAM burst ordering/width",
        )
    if label == "eviction":
        address = int(syms["profile_lines"], 16)
        line = [r for r in rows if int(r["address"], 16) == address]
        require(
            [r["write"] for r in line][:3] == ["0", "1", "0"]
            and int(line[1]["strobe"], 16) == 255
            and int(line[1]["value"], 16) == int(line[2]["value"], 16) == 93,
            "dirty writeback and reload",
        )
        boundary = int(syms["profile_boundary"], 16)
        require(
            all(
                any(
                    int(r["address"], 16) == boundary + off and r["write"] == "0"
                    for r in rows
                )
                for off in [0, 64]
            ),
            "adjacent boundary line installations",
        )
    identity = [
        (
            r["address"],
            r["write"],
            r["htrans"],
            r["hburst"],
            r["hsize"],
            r["strobe"] if r["write"] == "1" else "",
            r["value"],
        )
        for r in rows
    ]
    import hashlib, json

    receipt = dict(
        status="PASS",
        fixture=label,
        delay=delay,
        hardware=hardware.name,
        command=command,
        source_sha256=digest(source),
        elf_sha256=digest(elf),
        simulator_sha256=implementation["simulator_sha256"],
        events_sha256=digest(out / "events.json"),
        trace_sha256=digest(out / "beats.csv"),
        output_sha256=digest(out / "output.bin"),
        wait_histogram=dict(observed),
        read_beats=sum(r["write"] == "0" for r in rows),
        write_beats=sum(r["write"] == "1" for r in rows),
        completed_beats=len(rows),
        output_bytes_compared=1000,
        bus_sequence_sha256=hashlib.sha256(json.dumps(identity).encode()).hexdigest(),
    )
    save(out / "fixture.json", receipt)
    return receipt, events["total"]


def qualify(project, hardware_name, root):
    hardware = project / "builds" / hardware_name
    build = read(hardware / "build.json")
    cap = build["capacity_kib"]
    base = A1 / "directed"
    files = {
        key: (base / (key + ".S"), 26)
        for key in ["cache-cold", "cache-warm", "cache-independent"]
    }
    files["eviction"] = (A2 / "fixtures" / f"X5-d{cap}k-w4-l64.S", 47)
    all_cases = {
        key: run_fixture(project, hardware, key, source, count, root / key)
        for key, (source, count) in files.items()
    }
    cold, warm, ind = (
        all_cases[k][1] for k in ["cache-cold", "cache-warm", "cache-independent"]
    )
    require(
        cold["d_read_fills"] == warm["d_read_fills"] + 1 == ind["d_read_fills"]
        and cold["load_use"] == ind["load_use"] + 1,
        "cold/hit or dependency contrast",
    )
    require(
        cold["ahb_read_beats"] == warm["ahb_read_beats"] + 8
        and cold["d_cache_wait"] > warm["d_cache_wait"],
        "hit avoided external read",
    )
    if build["delay"]:
        baseline = read(
            root.parent / f"{build['core']}-k{cap}-l0" / "qualification.json"
        )
        for key, (receipt, events) in all_cases.items():
            old = baseline["cases"][key]
            for field in [
                "elf_sha256",
                "bus_sequence_sha256",
                "read_beats",
                "write_beats",
                "output_sha256",
            ]:
                require(receipt[field] == old[field], f"{key} changed {field}")
    save(
        root / "qualification.json",
        dict(
            status="PASS", hardware=build, cases={k: v[0] for k, v in all_cases.items()}
        ),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("project", type=Path)
    p.add_argument("hardware")
    p.add_argument("qualifications", type=Path)
    args = p.parse_args()
    qualify(args.project, args.hardware, args.qualifications / args.hardware)
