"""Build a complete-operator monitor using the kernel-window bench and Stage 1 events."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[4]
WORK = ROOT / "build/experiments/post-x5/stage-4"
sys.path.insert(0, str(ROOT))
from tools.cvw.prepare_xdwmac8 import prepare


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def build():
    work = WORK / "soc"
    work.mkdir(parents=True, exist_ok=True)
    tree = work / "overlay"
    record = prepare(ROOT / ".deps/cvw", tree)
    if (
        record["configurations"]["arch_project_xdwmac8"]["sha256"]
        != "9129b418c009d958ce61c267ddcbfaa4678188a7894b263a3cf603f8578d060e"
    ):
        raise ValueError("X5 configuration drift")
    base = ROOT / "tools/cvw/kernel_windows/kernel_window_tb.sv"
    bench_source = Path(__file__).with_name("kernel_window_tb.sv")
    bench = work / "kernel_window_tb.sv"
    bench.write_bytes(bench_source.read_bytes())
    decoder = (ROOT / "tools/cvw/custom_monitor.svh").read_text()
    decoder = (
        decoder[decoder.index("function automatic integer project_bank_index") :].split(
            "endfunction"
        )[0]
        + "endfunction"
    )
    if decoder not in bench.read_text():
        raise ValueError("Replay bank decoder differs from accepted X5 decoder")
    source = tree / "src"
    sources = [
        source / "cvw.sv",
        bench,
        *sorted(source.glob("*/*.sv")),
        *sorted(source.glob("*/*/*.sv")),
        ROOT / "tools/cvw/xqmac8/getenv.cc",
    ]
    command = [
        "verilator",
        "--binary",
        "--timing",
        "--assert",
        "-j",
        "4",
        "-Wno-fatal",
        "--top-module",
        "kernel_window_tb",
        "--Mdir",
        work / "obj",
        "-I" + str(ROOT / "tools/cvw/post_x5"),
        "-I" + str(tree / "config/shared"),
        "-I" + str(tree / "config/arch_project_xdwmac8"),
        *sources,
    ]
    env = dict(os.environ)
    if sys.platform == "darwin":
        env["SDKROOT"] = subprocess.check_output(
            ["xcrun", "--sdk", "macosx", "--show-sdk-path"], text=True
        ).strip()
        cxx = "/Library/Developer/CommandLineTools/usr/bin/clang++"
        command += ["-MAKEFLAGS", f"CXX={cxx} LINK={cxx}"]
    with (work / "build.log").open("w") as log:
        subprocess.run(
            command,
            stdout=log,
            stderr=subprocess.STDOUT,
            env=env,
            check=True,
            timeout=1800,
        )
    deps = [
        *sources,
        base,
        ROOT / "tools/cvw/custom_monitor.svh",
        ROOT / "tools/cvw/post_x5/events.svh",
        tree / "config/arch_project_xdwmac8/config.vh",
        tree / "config/shared/parameter-defs.vh",
    ]
    binary = work / "obj/Vkernel_window_tb"
    (work / "build.json").write_text(
        json.dumps(
            {
                "command": list(map(str, command)),
                "version": subprocess.check_output(
                    ["verilator", "--version"], text=True
                ).strip(),
                "integration_sha256": digest(tree / "integration.json"),
                "sha256": digest(binary),
                "sources": {str(p.relative_to(ROOT)): digest(p) for p in deps},
            },
            indent=2,
        )
        + "\n"
    )


if __name__ == "__main__":
    build()
