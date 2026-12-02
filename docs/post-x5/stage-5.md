# Stage 5 · Joint D-cache capacity and pointwise tiling

**Independent measurement status: PASS.** Across twelve matched full-model RTL points, frozen mixed at 64 KiB ran in 219,802,800 cycles, saving 19,500,316 cycles (8.15%, 1.0887×) against original 2×4 at 16 KiB. At fixed 64 KiB it saved 8,056,951 cycles over original 2×4. Holding its own ELF fixed, the change from 16 to 64 KiB saved 8,382,986 cycles. The corresponding additive interaction was +3,060,379 cycles. The fastest configuration at or below 16 KiB was frozen mixed at 16 KiB (228,185,786 cycles). These are zero-additional-latency results with standard invocation boundaries. Geometry-specific area and timing require the matched Stage 8 cohort.

## Measured matrix

Each row holds geometry fixed. Each column holds the loaded software image fixed. Lower cycles are faster. Independent repeats confirm the fastest point and every other cell within 0.5% of it.

| D-cache | Original 2×4 cycles | Global 4×2 cycles | Frozen mixed cycles | Global 4×2 interaction | Mixed interaction |
|---:|---:|---:|---:|---:|---:|
| 8 KiB | 246,523,716 | 235,155,977 | 234,848,632 | -907,433 | -557,754 |
| 16 KiB | 239,303,116 | 228,842,810 | 228,185,786 | +0 | +0 |
| 32 KiB | 235,697,226 | 225,651,059 | 225,002,978 | +414,139 | +423,082 |
| 64 KiB | 227,859,751 | 220,419,171 | 219,802,800 | +3,019,726 | +3,060,379 |

The 4 KiB original context point took 267,672,306 cycles. The fixed factorial comparison starts at 8 KiB. The six off-default global/mixed cells are new measurements. The fresh 16 KiB mixed control reproduced the Stage 4 full counter file byte for byte: 228,185,786 cycles and 166,985,509 retired instructions.

For tile T and capacity K, the interaction in cycles is C(K,T) − C(K,2×4) − C(16,T) + C(16,2×4). Positive values mean the combined saving was smaller than the sum of the isolated savings. Negative values mean the combined saving was larger. The zero entries follow from the reference choice.

[Full counter matrix](../../results/experiments/post-x5/stage-5/joint_cache_tiling.csv) · [Measured cycle matrix](../../results/experiments/post-x5/stage-5/joint-matrix.pdf) · [Capacity response](../../results/experiments/post-x5/stage-5/capacity-curves.pdf) · [Interaction](../../results/experiments/post-x5/stage-5/tiling-interaction.pdf)

## Capacity and software effects

| Tile policy | 16→64 KiB cycles saved | 16→64 KiB speedup | Change in D-cache fills | Change in D-cache blocking cycles | Change in nominal AHB read bytes | Change in nominal AHB write bytes |
|---|---:|---:|---:|---:|---:|---:|
| original 2×4 | 11,443,365 | 1.0502× | -1,143,817 | -11,445,410 | -73,204,288 | -117,248 |
| global 4×2 | 8,423,639 | 1.0382× | -841,983 | -8,430,727 | -53,886,912 | -142,528 |
| frozen mixed | 8,382,986 | 1.0381× | -840,151 | -8,412,837 | -53,769,664 | -144,960 |

Increasing capacity from 16 to 64 KiB saved 11,443,365 cycles on the original software and 8,382,986 on mixed software. The benefit of more capacity remained positive after tiling, but its absolute saving fell by 3,060,379 cycles (26.74% of the original capacity saving).

At 64 KiB the fastest policy installed 1,010,269 read lines and 111,065 write lines. It recorded 112,944 dirty writebacks and 29,865,484 load-use interlock events. Compare original 2×4 at the same geometry: 1,709,647 read fills, 110,784 write fills, 112,554 writebacks and 30,378,816 load-use events. Serviced accesses, nominal AHB beat/byte counts, MPKI and the exclusive cycle partition are in the CSV. Cache-induced waits and pipeline hazards can overlap. The measured event totals describe the association with cycle changes; they do not reconstruct a mutually exclusive causal decomposition.

## Operator contributions

The following savings use original 2×4 at 16 KiB as the common reference. The capacity-only column changes geometry with the original binary. The policy-only column changes software at the winning geometry. The last column compares the two endpoints. Positive values are fewer cycles.

| Operator family | Original 16→64 KiB | Tile change at 64 KiB | Endpoint saving |
|---|---:|---:|---:|
| Pointwise convolution | +5,825,922 | +8,495,597 | +14,321,519 |
| Depthwise 3x3 | +764,864 | -182,739 | +582,125 |
| Depthwise 5x5 | +4,842,159 | +7,824 | +4,849,983 |
| Other families and caller | +10,420 | -263,731 | -253,311 |

The largest individual measured savings were node 36 (Pointwise convolution, +1,159,096 cycles), node 33 (Depthwise 5x5, +1,032,990 cycles), node 37 (Depthwise 5x5, +1,027,309 cycles). The least favorable node change was node 61 (FULLY_CONNECTED, -319,879 cycles saved). Read the per-unit file for every node and the caller residual.

[All unit counters](../../results/experiments/post-x5/stage-5/joint_operator_counters.csv) · [All family counters](../../results/experiments/post-x5/stage-5/joint_family_counters.csv) · [Operator comparison](../../results/experiments/post-x5/stage-5/operator-families.pdf)

## Small-cache decision and integration inputs

The fastest 8 KiB software was frozen mixed at 234,848,632 cycles. Against original 2×4 at 64 KiB, its signed cycle difference (8 KiB candidate minus 64 KiB original) is +6,988,881. The fastest at or below 16 KiB differs from that same 64 KiB original by +326,035 cycles. At seed 1, the 16 KiB mixed configuration therefore finished 0.14% behind the 64 KiB original. It remains the software-scheduling control. No cache-area ranking follows from data capacity alone.

Carry frozen mixed at 64 KiB as the opt-in cycle candidate and frozen mixed at 16 KiB as the small-cache candidate. The production policy remains original 2×4 at 16 KiB. The manifest binds linked entry, return and output addresses, per-ELF Spike captures, binary and loaded-image hashes, Wally sources, geometry-specific simulator/config hashes and the full raw event/receipt identities.

[Selection and bridge contracts](../../results/experiments/post-x5/stage-5/selection.json) · [Loaded program identities](../../results/experiments/post-x5/stage-5/software_identities.json) · [Resolved RTL inventory](../../results/experiments/post-x5/stage-5/host_identity.json)

## Controls, alternatives and verification

The original, global and mixed policies retire 167,729,178, 166,732,467 and 166,985,509 instructions respectively at every tested capacity for that policy. Mixed retains 2×4 at pointwise nodes 7, 11 and 16 and uses 4×2 at the other 29 eligible nodes. It was selected at 16 KiB in Stage 4 and held fixed throughout this experiment. Every point uses RV64IMC with the existing X5 hardware, a 16 KiB I-cache, four-way D-cache with 64-byte lines, 64-bit AHB, enabled predictor, 128 MiB RAM and zero configured extra latency. Four WSL geometries passed the original directed eviction, boundary, coherent-output and rejection fixtures.

All accepted runs pass the exact 1,000-byte oracle for seed 1, clean target and simulator exits, the fatal check for any unblocked M-stage trap, independent Spike total and custom retirement counts, and the same 64 committed invocation windows. The Stage 2 and frozen Stage 4 original ELFs have identical allocated sections and PT_LOAD images despite different full-file hashes. The unchanged software retains its previous ISA, intermediate, seed-42 and sanitizer evidence by ELF identity. The documented zero-point Softmax reference failure remains a separate case. The retained Stage 4 global WSL simulator completed correctly. Its historical supervisor failed a keyword-argument check after simulation. Stage 4’s independent receipt validator accepted the underlying evidence, and the Stage 5 collector revalidates it directly. The exclusive cycle partition uses the Stage 1 dictionary. Actual AHB byte strobes, unique data reuse, hardware MAC utilization and trap counts as an independent event are unavailable from the monitor.

Optional 4 KiB global/mixed runs and geometry-specific per-node policy tuning were omitted to preserve the predeclared factorial study. The rejected initial fixture attempt and its relocation-sensitive ELF hash appear in the run index. The first local overlay regression setup lacked the pinned Wally checkout; the complete 22-test rerun with that dependency and all seven collector acceptance/rejection tests passed.

[Reproduction](stage-5-reproduction.md) · [Run index](../../results/experiments/post-x5/stage-5/run_index.json) · [Measurement schema](../../results/experiments/post-x5/stage-5/schema.json) · [Independent review](../../results/experiments/post-x5/stage-5/review.md)
