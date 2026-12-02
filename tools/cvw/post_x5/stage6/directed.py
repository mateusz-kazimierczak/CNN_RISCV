"""Check real scheduled templates against independent signed-dot and requantization oracles."""

import argparse
import json
import random
import subprocess

from study import ROOT, WORK, RESULTS
from compiler.build_evidence import digest
from tools.custom_isa import spike_command
from tools.xrequant.contract import pack, oracle

SHAPES = [
    (1, 8, 4),
    (2, 16, 8),
    (3, 24, 4),
    (4, 8, 4),
    (5, 16, 8),
    (6, 32, 4),
    (7, 320, 4),
    (8, 16, 8),
    (4, 16, 2),
    (5, 24, 6),
]


def cpp(schedule):
    rng = random.Random(0x600513)
    source = [
        "#define ARCH_PROJECT_PROJECT_NUMERICS 1",
        '#include "kernels/project/quantization.h"',
        '#include "kernels/xpostinc/pointwise_schedule.h"',
        '#include "kernels/xrequant/requant.h"',
        "using namespace arch_project;",
    ]
    cases = []
    for case, (p, k, c) in enumerate(SHAPES):
        x = [rng.randrange(-128, 128) for _ in range(p * k)]
        w = [rng.randrange(-128, 128) for _ in range(c * k)]
        x[:2] = [-128, 127]
        w[-2:] = [127, -128]
        bias = [rng.randrange(-4096, 4096) for _ in range(c)]
        if p == 8:
            bias[:4] = [-2147483648, 2147483647, -1, 1]
            w[: 4 * k] = [0] * (4 * k)
        desc = [
            pack(
                [0x40000000, 0x7FFFFFFF, 0x68199BBB, 0][i % 4],
                [0, -31, -7, 0][i % 4],
                -3,
                -100,
                96,
            )
            for i in range(c)
        ]
        golden = [
            oracle(
                bias[j] + sum(x[i * k + l] * w[j * k + l] for l in range(k)), desc[j]
            )
            & 255
            for i in range(p)
            for j in range(c)
        ]
        words = [
            t if t < 2**31 else t - 2**32
            for d in desc
            for t in (d & 0xFFFFFFFF, d >> 32)
        ]
        source += [f"bool test{case}() {{"]
        for name, dtype, values in [
            ("x", "int8_t", x),
            ("w", "int8_t", w),
            ("bias", "int32_t", bias),
            ("descriptors", "int32_t", words),
            ("golden", "uint8_t", golden),
        ]:
            source.append(
                f"alignas(8) static const {dtype} {name}[] = {{"
                + ",".join(map(str, values))
                + "};"
            )
        for pixels, chans in [(4, 2), (2, 4)]:
            if c % chans:
                continue
            source += [
                "{",
                f"using R = ScheduledPointwise{pixels}<PointwiseSchedule::{schedule},8,8,64>;",
                f"int8_t output[{p*c+2}]; for (auto& b : output) b=93;",
                f"pointwise_dot8_spatial{pixels}<{p},{k},{c},-3,-100,96,{chans},R,XRequantization,true>"
                "(x,w,bias,descriptors,nullptr,output+1);",
                f"if (output[0]!=93 || output[{p*c+1}]!=93) return false;",
                f"for (int j=0;j<{p*c};++j) if (uint8_t(output[j+1])!=golden[j]) return false;",
            ]
            if p >= pixels:
                # Independent test of both postincrement destinations on every group including the last.
                source += [
                    "const int8_t *a=x,*b=w;",
                    f"int64_t sums[{pixels}][{chans}]={{}};",
                    f'constexpr int step={16 if schedule=="S3" and k%16==0 else 8};',
                    f"for(int j=0;j<{k};j+=step) {{",
                    (
                        f"R::accumulate<{k}>(sums,a,b);"
                        if pixels == 4
                        else f"R::accumulate_postinc<{chans},{k}>(sums,a,b);"
                    ),
                    "if(a!=x+j+step || b!=w+j+step) return false;",
                    "}",
                ]
            source += ["}"]
        source += ["return true;", "}"]
        cases.append(f"test{case}()")
    source += ["int main(){ return (" + " && ".join(cases) + ") ? 0:1; }"]
    return "\n".join(source) + "\n"


def main(schedule, attempt):
    dest = WORK / "directed" / f"{schedule}-{attempt}"
    dest.mkdir(parents=True, exist_ok=False)
    src = dest / "fixture.cc"
    src.write_text(cpp(schedule))
    startup = ROOT / "build/xqmac8/acc64-tests/start.S"
    sdk = subprocess.check_output(["xcrun", "--show-sdk-path"], text=True).strip()
    flags = ["-std=c++17", "-I", ROOT]
    commands = [
        [
            "/Library/Developer/CommandLineTools/usr/bin/clang++",
            "-isysroot",
            sdk,
            *flags,
            "-O1",
            "-g",
            "-fsanitize=address,undefined",
            "-fno-sanitize-recover=all",
            src,
            "-o",
            dest / "native",
        ],
        [dest / "native"],
        [
            ROOT / ".deps/xpack-riscv/bin/riscv-none-elf-g++",
            *flags,
            "-O2",
            "-march=rv64imc",
            "-mabi=lp64",
            "-mcmodel=medany",
            "-ffreestanding",
            "-fno-builtin",
            "-fno-rtti",
            "-fno-exceptions",
            "-nostdlib",
            "-nostartfiles",
            src,
            startup,
            "-T",
            ROOT / "tflm/platform/rv64imc/link.ld",
            "-Wl,--no-relax",
            "-o",
            dest / "test.elf",
        ],
        *[
            [*spike_command("X5", kind), dest / "test.elf"]
            for kind in ("ordinary", "profile")
        ],
    ]
    for command in commands:
        subprocess.run(list(map(str, command)), check=True, cwd=ROOT, timeout=240)
    receipt = dict(
        status="PASS",
        schedule=schedule,
        seed="0x600513",
        shapes=SHAPES,
        source_sha256=digest(src),
        startup_sha256=digest(startup),
        elf_sha256=digest(dest / "test.elf"),
        native_sha256=digest(dest / "native"),
        commands=[list(map(str, c)) for c in commands],
    )
    (RESULTS / "tests" / f"directed-{schedule}-{attempt}.json").write_text(
        json.dumps(receipt, indent=2) + "\n"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("schedule")
    parser.add_argument("--attempt", default="a01")
    args = parser.parse_args()
    main(args.schedule, args.attempt)
