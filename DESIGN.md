# Architecture and implementation map

The workload is frozen W8A8 EfficientNet-Lite0: 64 operators, approximately
385 million logical MACs, UINT8 public input/output and INT8 internal activations.
The target is bare-metal RV64IMC. The implementation distinguishes ordinary
software optimization from ISA work and CV-Wally hardware performance.

| Component | Design and source |
|---|---|
| LiteRT Micro baseline A0 (historical B0) | [Runtime](tflm/README.md), [platform](tflm/platform/rv64imc/README.md), [model provenance](models/README.md) |
| SALT custom compiler B1.1 (config A0) | [Compiler](docs/compiler.md), `compiler/`, `kernels/reference/` |
| Cumulative optimized software B1 | [Software report](docs/B1-software-report.md), [experiment manifest](experiments/software.json), `kernels/project/`, `kernels/rv64imc/` |
| Grouped custom-ISA progression | [Hardware-era report](docs/hardware-optimization-report.md), [manifest](experiments/hardware.json), [ISA measurements](results/midterm/README.md) |
| Packed MAC Xqmac8 | [ISA/compiler](docs/xqmac8.md), [RTL](docs/cvw-xqmac8.md) |
| Exact requantization Xrequant | [ISA/compiler](docs/xrequant.md), [scheduling](docs/xrequant-optimization.md), [RTL](docs/cvw-xrequant.md) |
| Post-increment Xpostinc | [ISA/compiler](docs/xpostinc.md), [RTL](docs/cvw-xpostinc.md) |
| Eight-lane depthwise Xdwmac8 | [ISA/compiler](docs/xdwmac8.md), [RTL](docs/cvw-xdwmac8.md) |
| Packed RGB stem | [Software schedule using Xqmac8](docs/stem.md) |
| Measurement and provenance | [B0 contract](docs/profiling.md), [compiler contract](docs/compiler-profiling.md) |

Spike establishes retired instruction counts, instruction mix and exact outputs.
It does not establish hardware cycles, CPI, cache misses, area or Fmax. RTL and
synthesis evidence have separate directories and configurations. Per-node joins
use logical graph identity, never linked addresses.
The preserved [full-model RTL results](results/cvw/full-x5/README.md) cover A0 (stored as B0),
accepted B1 and X1–X5. The [synthesis status](results/synthesis/baseline/README.md)
records completed baseline cell-area and pre-layout timing estimates with
zero electrical/timing violations after DRC repair. The [X1 comparison](results/synthesis/x1/README.md)
also passes matched reports at +0.183544% area. The [X2 comparison](results/synthesis/x2/README.md)
passes at +0.352262% over B0, including verified independent checkpoint reload.
The [X3 comparison](results/synthesis/x3/README.md) passes at +0.487617% over B0
and +0.134879% over X2, including verified checkpoint reload. Setup slack is
only +0.00702286 ns. The [X4 comparison](results/synthesis/x4/README.md)
passes all four references and independent checkpoint reload at +0.737625%
over B0 and +0.248795% over X3, with +0.510475 ns slack. Physical Fmax remains
unavailable.

SALT prepares the graph, integer parameters and static memory offline. B1.1 keeps
reference kernels; B1.2–B1.7 progressively specialize arithmetic and traversal until
the target is independent of TFLM kernel headers. LiteRT remains the frozen
model source and oracle. No custom instruction is used in the B1 sequence.

The accepted B1 and historical experiment lineage are preserved. The
configuration manifests in `experiments/software.json` and
`experiments/hardware.json` specify code-generation options and comparison
parents. Capture identities and build hashes bind measurements to the executed
programs.

## Final X5 experiment controls

The experimental build retains the measured mixed register tile and S3/S4 pointwise schedule. It can add a two-level pointwise loop order through `--pointwise-macros`. Each iteration of the register tile completes its input-channel reduction and requantization before its stores. The outer blocks reorder independent outputs. An independent `--residual-policy` selects the two-tap depthwise path at individual nodes, the paired RGB stem and signed INT8 packed fully connected with corrected biases.

The RAM wait control and address-stream observer run in the testbench. The hardware feasibility study retained the existing store/load interlock and the pinned prefetch behavior. The committed compiler manifests and full-run receipts bind the optional policies to their tested executables and geometry. [Final experiment report](docs/post-x5/stages-9-12-integrated.md) · [Combined policy procedure](docs/post-x5/stages-9-12-reproduction.md)
