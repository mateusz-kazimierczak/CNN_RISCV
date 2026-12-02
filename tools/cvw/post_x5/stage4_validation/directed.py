"""Cross-check real tile templates with signed scalar dots and the independent ISA oracle."""

import argparse
import json
from pathlib import Path
import random
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from tools.custom_isa import spike_command
from tools.xqmac8.runtime import digest
from tools.xrequant.contract import pack, oracle

HERE = Path(__file__).resolve().parent


def vectors(four_pixels):
    random_bytes = random.Random(0x582504)
    lines = ["bool all_fixtures();"]
    checks = []
    expected_values = set()
    shapes = [(1, 8, 4), (2, 16, 8), (3, 24, 6), (5, 32, 8)]
    if four_pixels:
        shapes = [
            (1, 8, 4),
            (2, 16, 6),
            (3, 24, 2),
            (4, 16, 4),
            (5, 32, 6),
            (6, 8, 4),
            (7, 24, 8),
            (8, 32, 2),
        ]
    for case, (p, k, c) in enumerate(shapes):
        x = [random_bytes.randrange(-128, 128) for _ in range(p * k)]
        w = [random_bytes.randrange(-128, 128) for _ in range(c * k)]
        x[:2], w[:2] = [-128, 127], [127, -128]
        zero = (-128, 127, -7, 19)[case % 4]
        bias = [random_bytes.randrange(-4000, 4000) for _ in range(c)]
        corrected = [bias[o] - zero * sum(w[o * k : (o + 1) * k]) for o in range(c)]
        shifts = [-(0, 15, 1, 8, 31, 3, 9, 7)[o] for o in range(c)]
        desc = [pack(0x6754321A, shift, -3, -100, 96) for shift in shifts]
        golden = []
        for pix in range(p):
            for o in range(c):
                dot = sum((x[pix * k + j] - zero) * w[o * k + j] for j in range(k))
                value = oracle(bias[o] + dot, desc[o]) & 255
                golden.append(value - 256 if value >= 128 else value)
        expected_values.update(golden)
        words = []
        for d in desc:
            for word in [d & 0xFFFFFFFF, d >> 32]:
                words.append(word if word < 2**31 else word - 2**32)
        arrays = {
            "x": x,
            "w": w,
            "ux": [11] + x,
            "uw": [21, 22, 23] + w,
            "bias": corrected,
            "desc": words,
            "expected": golden,
        }
        for name, values in arrays.items():
            dtype = "int32_t" if name in {"bias", "desc"} else "int8_t"
            lines.append(
                f"alignas(8) static const {dtype} {name}{case}[] = {{"
                + ",".join(map(str, values))
                + "};"
            )
        if four_pixels:
            args = ", ".join(
                f"{n}{case}" for n in ("x", "w", "bias", "desc", "expected")
            )
            checks.append(f"check_four<{p},{k},{c}>({args})")
            continue
        for block in [2, 4]:
            if c % block:
                continue
            for spatial in ["false", "true"]:
                args = ", ".join(f"{n}{case}" for n in arrays)
                checks.append(f"check_paths<{p},{k},{c},{block},{spatial}>({args})")
    if not {-100, 96}.issubset(expected_values) or len(expected_values) < 6:
        raise ValueError("oracle fixtures lack clamp and interior coverage")
    return (
        "\n".join(lines),
        "bool all_fixtures() { return " + " &&\n".join(checks) + "; }\n",
        len(checks) if four_pixels else len(checks) * 2,
    )


def main(output, receipt, four_pixels):
    output.mkdir(parents=True, exist_ok=False)
    header, footer, calls = vectors(four_pixels)
    (output / "vectors.h").write_text(header)
    source = output / "main.cc"
    source.write_text('#include "pointwise_fixture.cc"\n' + footer)
    cc = (
        "/Library/Developer/CommandLineTools/usr/bin/clang++"
        if sys.platform == "darwin"
        else "c++"
    )
    sdk = (
        [
            "-isysroot",
            subprocess.check_output(["xcrun", "--show-sdk-path"], text=True).strip(),
        ]
        if sys.platform == "darwin"
        else []
    )
    common = ["-std=c++17", "-I", str(HERE), "-I", str(ROOT), "-I", str(output)]
    if four_pixels:
        common.append("-DSTAGE4_TEST_SPATIAL4=1")
    commands = []

    def execute(args):
        commands.append(list(map(str, args)))
        subprocess.run(commands[-1], check=True, timeout=180)

    execute(
        [
            cc,
            *sdk,
            *common,
            "-O1",
            "-g",
            "-fsanitize=address,undefined",
            "-fno-sanitize-recover=all",
            source,
            "-o",
            output / "native",
        ]
    )
    execute([output / "native"])
    # Use the same minimal target entry and HTIF convention as the upstream acc64 fixtures.
    startup = ROOT / "build/xqmac8/acc64-tests/start.S"
    elf = output / "tiles.elf"
    execute(
        [
            ROOT / ".deps/xpack-riscv/bin/riscv-none-elf-g++",
            *common,
            "-O2",
            "-march=rv64imc",
            "-mabi=lp64",
            "-mcmodel=medany",
            "-ffreestanding",
            "-fno-builtin",
            "-fno-exceptions",
            "-fno-rtti",
            "-nostdlib",
            "-nostartfiles",
            source,
            startup,
            "-T",
            ROOT / "tflm/platform/rv64imc/link.ld",
            "-Wl,--no-relax",
            "-o",
            elf,
        ]
    )
    for variant in ["ordinary", "profile"]:
        execute([*spike_command("X5", variant), elf])
    record = dict(
        status="PASS",
        shapes=8 if four_pixels else 4,
        calls_per_binary=calls,
        seed="0x582504",
        paths=(
            ["4×2 aligned post-increment"]
            if four_pixels
            else ["X5 aligned post-increment", "legal unaligned packed loads"]
        ),
        commands=commands,
        sha256={
            str(p.relative_to(ROOT)): digest(p)
            for p in (
                Path(__file__),
                HERE / "pointwise_fixture.cc",
                startup,
                source,
                output / "vectors.h",
                elf,
            )
        },
    )
    headers = [
        "kernels/rv64imc/pointwise.h",
        "kernels/xpostinc/pointwise.h",
        "kernels/xpostinc/memory.h",
        "kernels/xqmac8/dot8.h",
        "kernels/xrequant/requant.h",
        "tools/xrequant/contract.py",
    ]
    if four_pixels:
        headers.append("kernels/xpostinc/pointwise_spatial4.h")
    for name in headers:
        record["sha256"][name] = digest(ROOT / name)
    receipt.write_text(json.dumps(record, indent=2) + "\n")
    print(
        f"{calls} template/fixture comparisons per binary passed native ASan/UBSan, ordinary Spike and profiling Spike"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("receipt", type=Path)
    parser.add_argument("--spatial-four", action="store_true")
    args = parser.parse_args()
    main(args.output.resolve(), args.receipt.resolve(), args.spatial_four)
