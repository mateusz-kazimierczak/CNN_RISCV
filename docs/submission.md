# Project evaluation index

## Midterm ISA evaluation

The [midterm evaluation guide](midterm-submission.md) describes the workload,
checkpoint definitions, verification, benchmark commands, and measurement
boundaries. The [root README](../README.md#midterm-submission) provides the
source/deliverable index and expected instruction counts.

**Presentation:** [Quantized Neural-Network Acceleration on RV64IMC](https://docs.google.com/presentation/d/1C1yH6lDG07P288sPAHhANP2DuaQ6jViiKXMT8TjxvKU/edit?usp=sharing).

| Evaluation component | Evidence |
|---|---|
| Workload and model | [Bare-metal application](../tflm/efficientnet_lite0.cc), [model provenance](../models/README.md) |
| Software implementation | [SALT compiler](../compiler/), [kernels](../kernels/), [software analysis](B1-software-report.md) |
| ISA design and implementation | [Design map](../DESIGN.md), [ISA analysis](hardware-optimization-report.md), [Spike extensions](../tools/) |
| Functional verification | [Short ISA suites](midterm-submission.md#expected-results-and-verification), [compiler tests](../tests/compiler/) |
| Full-model ISA measurements | [Midterm results](../results/midterm/README.md), [benchmark commands](../EXPERIMENTS.md) |

`gmake midterm-tests` runs the short instruction suites, `gmake midterm-benchmark`
performs full-workload evaluation, and `gmake midterm-report` regenerates the
ISA-only comparison from retained evidence. These targets use Spike and require
no RTL snapshots or PPA tools. The [midterm scope](midterm-requirements.md) is
separate from the extended RTL evaluation below.

## Extended RTL and hardware-cost evaluation

The [combined Spike/RTL results](../results/submission/README.md) connect the
software progression to the accepted X1–X5 configurations and their archived
CV-Wally measurements.

| Component | Source and evidence |
|---|---|
| CV-Wally implementation | [RTL guides](../DESIGN.md), `rtl/`, `tools/cvw/` |
| Full-model simulation | [Baseline and software](../results/cvw/baseline/README.md), [packed MAC/requantization](../results/cvw/full-custom/README.md), [post-increment](../results/cvw/full-postinc/README.md), [depthwise bank](../results/cvw/full-dwmac/README.md), [packed stem](../results/cvw/full-x5/README.md) |
| Cycle/CPI comparisons | [Hardware-era results](../results/profiling/hardware-progression/README.md) |
| Synthesis configuration and scripts | [Synthesis workflow](../synth/README.md), `synth/configs/`, `synth/scripts/`, `synth/tcl/` |
| Hardware-cost measurement status | [B0](../results/synthesis/baseline/README.md), [X1](../results/synthesis/x1/README.md), [X2](../results/synthesis/x2/README.md), [X3](../results/synthesis/x3/README.md) and [X4](../results/synthesis/x4/README.md) have clean electrical/timing reports and verified checkpoint reloads; X5 shares X4 hardware |

Full-model RTL simulations cover A0 (historical `B0`), accepted B1, and X1–X5.
D1 and intermediate compiler substages have no separate full-model cycle
measurements. X4 and X5 use the same RTL configuration; X5 changes only the stem
software. The main X4 comparison includes D1's software correction, while the
ISA-only ablation compares D1 directly with X4.

RTL cycles and CPI describe the recorded simulated processor. Baseline synthesis
now provides mapped-cell area and a pre-layout critical path, with zero
electrical/timing violations after DRC repair. X1 adds 0.183544% area and meets
the same target with 1.02854 ns slack, confirmed by independent checkpoint reload.
X2's matched reports add 0.168409% area over X1 with 0.963474 ns slack; its
independent checkpoint reload is verified. X3 adds 0.134879% area over X2
with only 0.00702286 ns slack; all three comparisons and checkpoint reload pass.
X4 adds 0.248795% area over X3 with 0.510475 ns slack; all four comparisons
and checkpoint reload pass. The primary DC cohort is complete. Physical
frequency remains unavailable and cannot be inferred from instruction counts
or RTL cycles. The
[term-project assignment](../instructions.md) defines the broader hardware-cost
and final-report scope.

See the [final CAD run plan](final-cad-plan.md) for the five matched core builds,
operator-cycle measurements and optional RTL Architect checks.

## Reproduction and evidence packaging

[EXPERIMENTS.md](../EXPERIMENTS.md) indexes the individual software, ISA, RTL, and
synthesis commands. `gmake submission-report` regenerates the combined results
when the selected raw Spike captures and archived RTL snapshots are available.
RTL execution and collection use the pinned Linux/WSL workflow in the
[simulation guide](cvw-verilator.md).

`gmake submission-package` creates a local source/evidence archive, file manifest,
and checksum under `build/submission/`. It includes compact results, selected
immutable Spike captures, frozen LiteRT profiles, and archived RTL snapshots.
Downloaded dependencies/toolchains and machine-specific access settings are
excluded. Every packaged file is checked against its SHA-256 manifest.

Raw captures and generated builds are excluded from Git. The benchmark workflows
regenerate compiler/native evidence; archived RTL data is supplied separately
for combined-report validation. The midterm Spike-only workflow has no dependency
on that RTL data.
