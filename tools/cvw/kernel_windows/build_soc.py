"""Build the targeted replay monitor on the same three Wally configurations."""
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
WORK = Path(os.environ.get("CVW_KERNEL_WORK", ROOT / "build/cvw/kernel-windows")).resolve()
OVERLAYS = {"B1": ("wally", "rv64imc"), "X1": ("wally-xqmac8", "xqmac8"),
            "X2": ("wally-xrequant", "xrequant")}

def build(stage):
    overlay, config = OVERLAYS[stage]
    tree = ROOT / "build/cvw" / overlay
    source = tree / "src"
    sources = [source / "cvw.sv", Path(__file__).with_name("kernel_window_tb.sv"),
               *sorted(source.glob("*/*.sv")), *sorted(source.glob("*/*/*.sv"))]
    output = WORK / stage / "soc"
    output.mkdir(parents=True, exist_ok=True)
    command = ["verilator", "--binary", "--timing", "--assert", "-j", "3", "-Wno-fatal",
               "--top-module", "kernel_window_tb", "--Mdir", output,
               "-I" + str(tree / "config/shared"), "-I" + str(tree / "config" / ("arch_project_" + config)),
               *sources, ROOT / "tools/cvw/xqmac8/getenv.cc"]
    env = dict(os.environ)
    if sys.platform == "darwin":
        env["SDKROOT"] = "/Library/Developer/CommandLineTools/SDKs/MacOSX.sdk"
        cxx = "/Library/Developer/CommandLineTools/usr/bin/clang++"
        command += ["-MAKEFLAGS", f"CXX={cxx} LINK={cxx}"]
    with (output.parent / "soc-build.log").open("w") as log:
        subprocess.run(command, env=env, stdout=log, stderr=subprocess.STDOUT, check=True)

if __name__ == "__main__":
    build(sys.argv[1])
