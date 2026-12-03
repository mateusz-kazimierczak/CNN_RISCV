"""Run matched store/load and prefetch probes on private Wally overlays."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess


ROOT = Path(__file__).resolve().parents[4]
CONFIG = "arch_project_xdwmac8"
BASE = Path("sim/verilator/wkdir") / (CONFIG + "_testbench") / "Vtestbench"
EXPECTED = bytes((i ^ 0x5A) & 255 for i in range(1000))
ACCESS = {
    "same": ("sd t2, 0(t4)", "ld t5, 0(t4)", "-63"),
    "partial": ("sb t2, 1(t4)", "lhu t5, 0(t4)", "0xc100"),
    "same-line": ("sd t2, 0(t4)", "ld t5, 8(t4)", "0"),
    "different-line": ("sd t2, 0(t4)", "ld t5, 64(t4)", "0"),
    "postinc": (".insn i 0x7b, 3, t2, t4, 0", ".insn i 0x2b, 3, t5, t4, 8", "-63"),
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_asm(path, body, signature):
    template = (ROOT / "tools/cvw/smoke.S").read_text()
    code = f"  la t4, scratch\n  li t2, -63\n  li t3, {signature}\n"
    code += "\n".join(f"  {insn}" for insn in body)
    if any("0x2b" in insn for insn in body):
        code += "\n  la t6, scratch\n  addi t6,t6,8\n  bne t4,t6,6f"
    code += "\n  bne t5, t3, 6f\n  li a0, 0\n  ret\n6: li a0, 1\n  ret\n"
    template = re.sub(r"(?<=\nsmoke_invoke:\n).*?(?=\.size smoke_invoke)",
                      lambda _: code, template, flags=re.S)
    path.write_text(template.replace(".balign 8\nscratch: .quad 0",
                                     ".balign 64\nscratch: .zero 128"))


def run_case(overlay, dest, bin_dir, body, value):
    dest.mkdir()
    source = dest / "probe.S"
    elf = dest / "probe.elf"
    obj = dest / "probe.o"
    write_asm(source, body, value)
    env = dict(os.environ, WALLY=str(overlay), JOBS="2",
               PATH=str(bin_dir) + os.pathsep + os.environ["PATH"])
    for suffix in ("nm", "objdump", "objcopy", "readelf"):
        link = bin_dir / f"riscv64-unknown-elf-{suffix}"
        if not link.exists():
            link.symlink_to(bin_dir / f"riscv-none-elf-{suffix}")

    def invoke(command):
        return subprocess.check_output(command, env=env, text=True)

    invoke(["riscv-none-elf-as", "-march=rv64imc", "-mabi=lp64", source, "-o", obj])
    invoke(["riscv-none-elf-ld", "-m", "elf64lriscv", "-T", ROOT / "tflm/platform/rv64imc/link.ld",
            obj, "-o", elf])
    invoke(["python3", overlay / "bin/elf2hex", elf, str(elf) + ".memfile"])
    invoke(["bash", overlay / "bin/extractFunctionRadix.sh", elf, str(elf) + ".objdump"])
    syms = {fields[-1]: fields[0] for line in
            invoke(["riscv-none-elf-nm", elf]).splitlines()
            if len(fields := line.split()) == 3}
    flags = [
        f"+PROJECT_ENTRY={syms['smoke_invoke']}",
        f"+PROJECT_RETURN={syms['smoke_return']}",
        f"+PROJECT_OUTPUT_POINTER_PC={syms['smoke_output_pointer_load']}",
        "+PROJECT_MAX_CYCLES=500000",
        f"+PROJECT_CUSTOM_METRICS={dest}/custom.json",
        f"+PROJECT_EXPECTED_POSTLOAD={sum('0x2b' in insn for insn in body)}",
        f"+PROJECT_EXPECTED_POSTSTORE={sum('0x7b' in insn for insn in body)}",
        f"+PROJECT_BANK_METRICS={dest}/bank.json",
        "+PROJECT_BANK",
        "+PROJECT_EXPECTED_xdwmac8=0",
        *(f"+PROJECT_EXPECTED_xdw{op}{i}=0" for op in ("set", "get") for i in range(4)),
        f"+PROJECT_PROFILE={dest}/events.json",
        f"+PROJECT_METRICS={dest}/metrics.json",
        f"+PROJECT_OUTPUT_FILE={dest}/output.bin",
    ]
    command = ["python3", overlay / "bin/wsim", CONFIG, elf,
               "--sim", "verilator", "--name", dest.name, "--args", " ".join(flags)]
    with (dest / "simulation.log").open("w") as log:
        subprocess.run(command, env=env, stdout=log, stderr=subprocess.STDOUT,
                       check=True, timeout=600)
    if not (
        "SUCCESS! All tests ran without failures." in (dest / "simulation.log").read_text()
        and (dest / "output.bin").read_bytes() == EXPECTED
    ):
        raise ValueError(f"{dest.name} failed output or simulator exit")
    total = json.loads((dest / "events.json").read_text())["total"]
    return {
        "elf_sha256": sha(elf),
        "source_sha256": sha(source),
        "events_sha256": sha(dest / "events.json"),
        "output_sha256": sha(dest / "output.bin"),
        **{key: total[key] for key in ("cycles", "instructions", "store_load_interlock",
                                       "d_read_fills", "ahb_read_beats", "d_cache_wait")},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("overlay", type=Path)
    parser.add_argument("toolchain", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--enable-zicbop", action="store_true")
    args = parser.parse_args()
    root = args.destination.resolve()
    root.mkdir(parents=True)
    overlay = root / "overlay"
    shutil.copytree(args.overlay.resolve(), overlay, symlinks=True)
    config = overlay / "config" / CONFIG / "config.vh"
    if args.enable_zicbop:
        original = config.read_text()
        old = "localparam logic ZICBOP_SUPPORTED = 0;"
        if original.count(old) != 1 or config.is_symlink():
            raise ValueError("expected one disabled Zicbop parameter in a private config")
        config.write_text(original.replace(old, old.replace(" = 0", " = 1")))
    bin_dir = root / "bin"
    bin_dir.mkdir()
    for tool in args.toolchain.resolve().glob("riscv-none-elf-*"):
        (bin_dir / tool.name).symlink_to(tool)
    cases = {}
    for name, (store, load, expected) in ACCESS.items():
        cases[f"{name}-adjacent"] = ([store, load, "addi t6, zero, 7"], expected)
        cases[f"{name}-separated"] = ([store, "addi t6, zero, 7", load], expected)
    # Only the hint encoding differs. x0 discards the corresponding ORI write.
    for name, prefix in {"cold": [], "warm": ["ld t6, 64(t4)"]}.items():
        for hint, suffix in ((".word 0x041ee013", "hint"), (".word 0x00000013", "nop")):
            cases[f"{name}-{suffix}"] = (
                prefix + [hint, "addi t6, zero, 7", "ld t5, 64(t4)"], "0")
    results = {name: run_case(overlay, root / name, bin_dir, body, expected)
               for name, (body, expected) in cases.items()}
    for name in ACCESS:
        adjacent, separated = (results[f"{name}-{kind}"] for kind in ("adjacent", "separated"))
        if (adjacent["store_load_interlock"], separated["store_load_interlock"]) != (1, 0):
            raise ValueError(f"{name}: store/load classification differs")
    for locality in ("cold", "warm"):
        hint, nop = (results[f"{locality}-{kind}"] for kind in ("hint", "nop"))
        for key in ("cycles", "instructions", "d_read_fills", "ahb_read_beats", "d_cache_wait"):
            if hint[key] != nop[key]:
                raise ValueError(f"{locality}: hint changed {key}")
    (root / "probes.json").write_text(json.dumps({
        "simulator_sha256": sha(overlay / BASE),
        "config_sha256": sha(config),
        "zicbop_enabled": args.enable_zicbop,
        "results": results,
    }, indent=2) + "\n")


if __name__ == "__main__":
    main()
