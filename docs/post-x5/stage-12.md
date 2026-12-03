# Stage 12 Wally microarchitecture feasibility

The result is **no hardware change**. The existing store/load interlock protects a shared cache-data access path. Enabling the pinned Zicbop decoder produced identical demand behavior in the directed probes. The trace model found specific opportunities for prefetch at short transfer times, with weak long-wait feasibility for the two tested weight streams.

## Store followed by load

The pinned controller at Wally revision `712ee9719467e9e9987cebd55926ae8e01b08770` asserts `MemRWD[1] & MemRWE[0]`. The cache data set mux prioritizes the current write over the address needed by the following access. The same cache data RAM instance reads and writes through one set address. Different addresses can therefore still conflict structurally.

| Probe | Adjacent cycles | With one independent instruction between the accesses |
|---|---:|---:|
| Same address, full word | 21 | 21 |
| Partial-byte overlap | 22 | 22 |
| Different words in one line | 21 | 21 |
| Different lines | 31 | 31 |
| Same address, zero-increment store and post-increment load | 25 | 24 |

Each adjacent test counted one store-to-load interlock. The corresponding separated test counted zero. Both execute the same number of instructions, including the independent instruction and data signature checks. The different-line case includes a demand read fill. The post-increment case checks both the data value and final pointer. The Stage 7 dirty-eviction fixtures and existing precise-exception tests remain the reference for those behaviors. No change was made to the interlock. [Stage 7 fixtures](stage-7.md) · [Xpostinc checks](../../results/cvw/xpostinc/README.md)

## Existing Zicbop decoder

The experiment rebuilt the private simulator with `ZICBOP_SUPPORTED=1`. The pinned controller recognizes the prefetch hint encodings and propagates a data hint to the LSU boundary. The LSU input has no consumer in the pinned implementation, and the instruction-prefetch signal terminates at the core wiring.

A 32-bit `prefetch.r` hint targeted the same line as a following load, separated by independent arithmetic. The control replaced the hint with a 32-bit NOP. Cold hint and control both took 21 cycles, with one data read fill and eight read beats. The warm versions both took 22 cycles with identical traffic, including the warmup load. These matches held with the decoder enabled and disabled. [Directed receipts](../../results/experiments/post-x5/stage-12/)

## One-extension decision

The Stage 11 next-line model flagged 83.7% and 88.9% of demand misses in the two traced pointwise windows, but only 36 and 4 demand misses respectively fit an independent 168-cycle RAM-idle span before demand. Depthwise had lower predictor accuracy and potentially substantial extra traffic. The observations justify further investigation of when the bus can overlap a request with useful work. They provide insufficient evidence to add or qualify a stream buffer in this round. [Validated trace analysis](stage-11.md)

A complete scheduled 2×4 or 4×2 tile consumes two reused packed operands and four reused packed operands per group of eight packed MACs. No packed load in that full tile has exactly one MAC consumer. The original single-pixel tails offer at most 306,944 single-consumer weight groups across 32 pointwise operators. That is an instruction-removal bound before checking legal encodings, post-increment effects, register lifetimes and pipeline timing. Stem and packed fully connected have separate reuse patterns. No fused load/MAC instruction was implemented. [Per-node bound](../../results/experiments/post-x5/stage-12/fusion-bound.json)

## Reproduction

Use the verified Stage 6 macOS simulator. The enabled variant changes only the private configuration flag. The generated assembly and raw counter files identify each condition.

```sh
v=../arch_project-stage6/build/experiments/post-x5/stage-6/full/hardware/overlay
toolchain=../arch_project/.deps/xpack-riscv/bin
w=build/experiments/post-x5/stage-12
python3 -m tools.cvw.post_x5.stage12.lsu_probe "$v" "$toolchain" "$w/reproduce-off"
python3 -m tools.cvw.post_x5.stage12.lsu_probe "$v" "$toolchain" "$w/reproduce-on" --enable-zicbop
python3 -m tools.cvw.post_x5.stage12.fusion_bound \
    ../arch_project-stage6/build/experiments/post-x5/stage-6/layer/kernel_plan.json \
    results/experiments/post-x5/stage-6/schedule_selection.json
```
