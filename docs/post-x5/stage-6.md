# Stage 6 · Pointwise load-use scheduling on RV64IMC

**Independent cohort PASS.** The replay-selected schedule took 206,417,543 cycles in each of two full RTL runs. Both complete event files, including all 64 windows, were byte-identical. Independent reciprocal review verified the linked binaries, raw Spike histograms, replay decisions, full-run repeat and bridge contract. [Peer review](../../results/experiments/post-x5/stage-6/reviews/stage-6-by-stage-8.json) At the same 16 KiB D-cache geometry this saves 21,768,243 cycles against frozen mixed. [Independent repeat](../../results/experiments/post-x5/stage-6/full-rtl/layer-repeat-a01/validation.json)

## Reference and measurement

The fresh frozen mixed baseline reproduced **228,185,786 cycles, 166,985,509 instructions and 29,865,484 load-use interlocks**. Its complete event file, including all 64 operator windows, was byte-identical to Stage 4. The 32 eligible pointwise operators accounted for 135,695,673 cycles, 22,416,588 load-use interlocks and 338,537,472 of the model’s 385,187,552 logical MACs. Twenty-nine nodes used 4×2, while nodes 7, 11 and 16 used 2×4. Newly regenerated unscheduled mixed and production 2×4 controls both reproduced every allocated section and PT_LOAD segment of their retained ELFs. [Baseline receipt](../../results/experiments/post-x5/stage-6/full-rtl/mixed-s0-a01/validation.json) · [Unscheduled image comparisons](../../results/experiments/post-x5/stage-6/tests/unscheduled-equivalence.json)

All software ran against the same 16 KiB D-cache and 16 KiB I-cache, four ways and 64-byte lines, 64-bit AHB, enabled prediction and zero configured external wait. Full inference begins at committed invocation entry and excludes the committed caller return site. It retains intervening edges and startup cache state. The monitor observes cache fills at line installation, D-cache blocking at the cache wait signal and nominal AHB transfer bytes at the bus. These observations overlap. Stage 6 adds no architectural instructions, cache blocking, hardware monitor, fence or NOP. [Source and event definitions](../../results/experiments/post-x5/stage-1/event_dictionary.json)

## Linked dependencies and schedules

On the frozen full ELF, node 4 loads its first four-pixel activation at `0x800003ac` and consumes it in Xqmac8 at `0x800003b0`. Three ordinary aligned loads immediately precede their first Xqmac8 at `0x800003b8`, `0x800003c4` and `0x800003d0`. The two-output weight operands survive across all four pixels. The 2×4 path is symmetric. Node 7 immediately consumes the post-incremented weight loaded at `0x800005e2`, and subsequently loads three independent weight rows. Each accumulator follows its own input-channel recurrence. Both pointer streams advance eight bytes per group. The aligned post-increment helper declares the loaded register early-clobber and separately updates its base. Xqmac8 reads its previous destination and produces a sign-extended 32-bit result in an RV64 register. [Linked per-node schedules](../../results/experiments/post-x5/stage-6/linked_schedule.csv) · [Producer and consumer PCs](../../results/experiments/post-x5/stage-6/dependency_sites.csv)

The pinned controller sets `LoadStallD` on `(MemReadE | SCE) & MatchDE`. `MatchDE` compares E's nonzero destination against Decode's Rs1, Rs2 and the old destination of Xqmac8. The Stage 1 monitor counts the event only for a valid D/E decode bubble with Decode held and Execute advancing. The table links actual executed load and consumer PCs through the independent Spike histogram. RTL supplies aggregate per-window counts. Per-PC bubble attribution was unavailable. The linked ordering is sufficient to distinguish an updated pointer from the loaded value and to check whether a new schedule changed the intended dependency distance.

| ID | Issued scheduling experiment |
|---|---|
| S0 | Frozen mixed operand order and unchanged tail paths. |
| S1 | Express the four independent stream loads before the dependent MACs. GCC can move ordinary loads back to their first uses. Node 4 retained four immediately consumed loads. |
| S2 | Interleave pairs of independent accumulators. GCC creates longer distances on some nodes, while reusing a single loaded register on others. |
| S3 | Apply S2 twice per loop iteration for depths divisible by 16. For odd group counts, keep single-group steps and the original exact end pointer. No final speculative read occurs. |
| S4 | Constrain only the ordinary aligned loads with a volatile single-instruction `ld` and an exact eight-byte memory input. Interleave them with existing post-increment and Xqmac8 operations. Node 4's primary operands now have at least two intervening instructions. GCC allocates registers and handles the ABI. |

The kernel header is opt-in via a per-node compiler selection. Post-increment addressing, packing, eight independent accumulators, bias correction, requantization, channel blocks, spatial tails, arena layout, output semantics and compiler flags were frozen. Source, manifest and C++ build evidence identify the actual schedule used by each binary. [Kernel implementation](../../kernels/xpostinc/pointwise_schedule.h) · [Issued schedule figure](../../results/experiments/post-x5/stage-6/figures/issued-schedule.svg)

## Complete-node screening

Each ELF replayed nodes 4, 9, 14, 23, 32, 42, 57, 58, 7, 11, 16, 36 and 20 in that order, followed by the depthwise bank control. Node 36 tied for the fourth-highest frozen pointwise load-use count. Node 20 had the lowest. The full-model linked profile counted 7,740 stack accesses at node 58 and 14 at node 4 under S0. All variants saw identical real input activations, output bytes, operator order and logical work. Node 8 is excluded from all pointwise sums. The separate remaining-19 batch covers the other pointwise operators in ascending order.

| Schedule | Screen cycles | Instructions | Load-use | D-cache blocking | Dynamic stack loads | Dynamic stack stores |
|---|---:|---:|---:|---:|---:|---:|
| S0 | 64,942,077 | 47,876,430 | 10,416,700 | 4,757,765 | 7,835 | 156 |
| S1 | 62,662,177 | 47,939,540 | 8,332,432 | 4,759,272 | 10,913 | 8,994 |
| S2 | 59,472,263 | 48,177,674 | 5,013,616 | 4,762,488 | 11,683 | 11,672 |
| S3 | 56,807,645 | 46,917,611 | 2,628,972 | 4,758,741 | 4,003 | 3,981 |
| S4 | 54,100,562 | 47,926,171 | 667,888 | 4,754,086 | 28,208 | 18,621 |

S4 and S3 advanced by lowest complete-window cycle sum. Both beat S0 despite different register-pressure tradeoffs. Node 58 illustrates the difference. S3 retired 4,879,012 instructions with 37 direct stack accesses and 1,603,852 interlocks, taking 7,394,656 cycles. S4 retired 5,063,333 instructions with 38,458 stack accesses and 67,840 interlocks, taking 6,077,018 cycles. S0 took 7,241,150 cycles. Dynamic stack references include ABI saves and restores; code footprint sums count executed PCs within each window including callees. [Screen result and frozen decision](../../results/experiments/post-x5/stage-6/screen_selection.json) · [Interlocks versus cycles](../../results/experiments/post-x5/stage-6/figures/screen-interlocks-cycles.svg) · [Stack traffic and code footprint](../../results/experiments/post-x5/stage-6/figures/screen-stack-code.svg)

The 32-window sums were 136,140,607 cycles for S0, 115,821,495 for S3 and 113,224,547 for S4. The per-node policy selected S4 on 18 nodes and S3 on 14, with a sum of 112,420,278 cycles. These values measure isolated complete operators. Each batch has its own startup and cache history. Global S4 and the distinct per-node policy qualified for full inference. All choices were frozen before either full model was measured. [Replay decision](../../results/experiments/post-x5/stage-6/replay_selection.json) · [Per-operator replay results](../../results/experiments/post-x5/stage-6/schedule_replay.csv)

## Verification

The new full ELFs passed independently linked ordinary Spike and paired identical PC-histogram profiles, the full seed-42 target check and native/intermediate tensor comparisons under ASan/UBSan. Baseline, zeros, maximum, alternating, ramp, seed 42 and seed deadbeef matched the full oracle. The reference zero-point case retains its documented Softmax failure after 62 intermediate arrays. Directed arithmetic tests covered both tile layouts, depths 8, 16, 24, 32 and 320, all four spatial-tail residues, two- and four-channel multiples, extreme signed lanes, INT32 bias endpoints, rounding and saturation, output canaries and the final values of both post-increment pointers. The separate accumulator suite covered 10,752 vectors, a 64-step chain and 72 schedule fixtures. Eighty-two compiler and related regression tests passed. [Verification receipts](../../results/experiments/post-x5/stage-6/tests) · [Reproduction](stage-6-reproduction.md)

## Full inference at fixed 16 KiB

The per-node schedule saved **21,768,243 cycles (9.540%, 1.10546×)** against frozen mixed. It also beat global S4 by 362,588 cycles. All 32 eligible pointwise windows improved over S0 in the full invocation. Their 21,988,109-cycle improvement was offset by 219,866 cycles elsewhere in the model and wrapper. The largest individual savings came from nodes 4 (1,505,305 cycles) and 58 (1,459,415). [Full comparison](../../results/experiments/post-x5/stage-6/full_model_comparison.csv) · [Operator windows](../../results/experiments/post-x5/stage-6/full_model_operator_counters.csv)

| Measured full inference | S0 mixed | Global S4 | Replay-selected layer policy |
|---|---:|---:|---:|
| Cycles | 228,185,786 | 206,780,131 | **206,417,543** |
| Retirements | 166,985,509 | 167,167,065 | 165,948,342 |
| CPI | 1.36650 | 1.23697 | 1.24387 |
| Pointwise cycles | 135,695,673 | 115,044,228 | 113,707,564 |
| Load-use interlocks | 29,865,484 | 8,560,064 | 8,672,736 |
| D-cache blocking cycles | 20,694,891 | 20,729,179 | 20,693,771 |
| D-cache read / write fills | 1,847,851 / 113,634 | 1,851,550 / 113,512 | 1,848,040 / 113,493 |
| Load / store instructions | 60,771,947 / 16,249,222 | 60,851,178 / 16,326,501 | 60,822,317 / 16,297,684 |
| Linked .text bytes | 37,368 | 37,740 | 37,720 |

The selected full policy avoided 21,192,748 load-use events and 1,037,167 retirements. D-cache blocking changed by 1,120 cycles, while dynamic memory instructions increased by 98,832 and linked text grew by 352 bytes. All builds used 5,724,248 bytes of .rodata and 1,505,424 bytes of .bss. Node 1, the unchanged stem, incurred 413,500 more cycles with identical retirement and load-use counts. Its exclusive no-retirement IFU-only bucket rose by 413,524. Its I-cache wait counter rose by 27. The evidence locates this regression in front-end waiting. Attribution to an individual fetch PC would require additional instrumentation. Code addresses and inherited machine state differ across the linked ELFs. [Measured full progression](../../results/experiments/post-x5/stage-6/figures/full-inference.svg) · [Pointwise cycle savings](../../results/experiments/post-x5/stage-6/figures/pointwise-cycle-savings.svg)

If each counted S0 pointwise load-use bubble alone cost exactly one exposed cycle and every other cycle stayed fixed, eliminating all 22,416,588 such bubbles would save 9.824% of the original invocation. That conditional sensitivity calculation has no cache or memory-wait terms. The observed speedup above uses measured full cycles and includes layout, instruction, front-end and memory effects.

The accepted opt-in ELF is `74167b16afd184965b8ef7f1d1797078217f8e87ee57a01dfe250524caf70029` with independent Spike profile `b3d51862d158fbe4a4236f6d45c53a84b765e13bc226c6af3c77f699c3fdfe48`. Use its own linked map, 64 unit boundaries and per-opcode expectations for cache and latency bridges. A new tiling policy or new geometry requires a matched measurement. Production X5 continues to select 2×4. [Selection and bridge export](../../results/experiments/post-x5/stage-6/schedule_selection.json)
