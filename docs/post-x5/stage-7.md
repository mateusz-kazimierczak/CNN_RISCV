# Stage 7. External-memory latency sensitivity

The independent cohort passed reciprocal review on `5e59d0a3765096bc3c092d72fffe4f9c37ed02a8`. The reviewer checked the 17 raw attempts, 1,024 nominal operator windows, 20 paired contrasts and 12 interval slopes. The directed review covered 48 fixtures and 9,984 completed RAM beats.

The independent experiment holds the program fixed at each of four additional memory waits. It uses the original scalar B1 at 16 KiB, original X5 2×4 at 16 KiB, and the frozen Stage 4 mixed X5 at both 16 and 64 KiB. Each D-cache has four ways and 64-byte lines. The I-cache is 16 KiB throughout. Production X5 uses the original 2×4 policy.

## What the parameter measures

The pinned Wally `ram_ahb` slave exposes `P.RAM_LATENCY`. A RAM transfer starts on a rising HCLK edge with HREADY, HSELRam and HTRANS[1] asserted. Its data phase completes on the next rising edge with HREADY asserted. For positive L, the built-in READY/DELAY state machine holds that data phase for L additional edges. The rule applies to each read and write beat, including the first and subsequent beats of a burst. The full firmware runs from reset on the modeled 128 MiB uncore RAM at 0x80000000. The separate external-memory region and memory-mapped peripherals are disabled. The RAM and boot ROM are cacheable in this configuration and supervisor virtual memory is disabled, so the fixture has no supported uncached alias to test.

A single-port read immediately following a write already incurs one wait edge at L=0. At positive L the model overlaps this turnaround with the configured wait. The tested completion distance in rising edges is `1 + max(L, immediate_write_to_read_turnaround)`. The absolute timestamp of a cache miss includes the CPU's own cache/bus state-machine overhead. Increasing L therefore need not add exactly L multiplied by the number of nominal bus beats to total invocation cycles.

The configuration change is limited to the existing RAM parameter. A passive testbench observer binds the accepted address to the eventual data phase. It records true RAM wait edges and completed write strobe bytes in the invocation, and enables a compact accepted/completed beat trace for directed fixtures only. The Stage 1 event dictionary remains in force. Nominal AHB bytes count transfer size at address acceptance. Actual write bytes count asserted strobe lanes at data completion. D-cache blocking, IFU wait, load-use interlocks and RAM wait have overlapping scopes.

## Directed protocol evidence

The three hardware/geometry pairs each passed four fixture programs at all four delays. The independent reviewer decoded 9,984 completed beats from the raw traces, including 288 writes. Every burst comprised eight ordered, aligned 64-bit beats. Every positive-delay fixture executed the exact zero-delay fixture ELF, produced the same RAM transfer sequence and data, and returned the expected 1,000 coherent bytes. The eviction test forced a dirty line out of a four-way set, checked the written data and reloaded the original value. Separate stores and loads on opposite sides of a cache line verified both neighboring lines.

| 16 KiB X5 directed invocation | L=0 | L=5 | L=10 | L=20 |
|---|---:|---:|---:|---:|
| Cold aligned line and dependent consumer, cycles | 84 | 284 | 484 | 884 |
| Repeated hit and dependent consumer, cycles | 74 | 234 | 394 | 714 |
| Cold aligned line and independent consumer, cycles | 83 | 283 | 483 | 883 |
| Dirty eviction, reload and boundary accesses, cycles | 189 | 707 | 1,227 | 2,267 |

The cold-versus-hit contrast adds one line installation and eight accepted read beats. Its measured cycle difference is 10 + 8L. Decoupling the consumer removes one load-use interlock and one cycle at every L. In the eviction firmware the L=0 trace has 261 immediate responses and three one-edge read-after-write waits. At L=20 all 264 beats incur exactly 20 wait edges. Protocol traces span the full fixture execution, while the table reports the hand-counted invocation only.

## Software controls

Canonical input and output SHA-256 digests are `656c4935ee43649bf2d57b7b82e4394ea1c9a528b6c0c63148b8c787362d976b` and `6df1afb3691f347c05e8e671989c0c2121a6a295ec52a38b11c1422db03e070e`. The three archived Spike captures were independently reopened. Each contains two identical event and per-PC captures, plus an ordinary Spike oracle run. The linked binaries and regenerated maps match every allocated section and PT_LOAD segment. Every full-model run validates all 64 M-stage unit windows and the full invocation against the identity-specific Spike contract. For X5, the only linked post-increment opcodes are xldpi and xsbpi, which makes the monitored load/store buckets sufficient to verify individual forms. All nine depthwise bank forms have separate counters. The previously documented zero-point Softmax failure is retained as an expected limitation outside the canonical seed-1 cohort.

At 16 KiB the new zero-delay original X5 and mixed X5 event files match the historical complete records byte for byte at 239,303,116 and 228,185,786 cycles. The new observer measures 114,386 and 115,209 RAM wait edges respectively even at zero configured extra latency. B1's historical invocation has no unit rows. Stage 7 independently recovers its 64 linked caller-return windows and checks their retirements against its original Spike capture.

At 64 KiB, the zero-delay mixed inference took 219,802,800 cycles. Its full event stream (including all 64 operators), custom counters, primary metrics and oracle bytes matched both the Stage 5 nominal and repeat stock measurements. The two observers used different simulator executables with the same cache configuration and ELF. The event SHA-256 is `a52e6f48ea7d0f2d82199efef56ff6e61485fa3145497af9cb30a77d2d8bcd17`.

The complete raw data, normalization denominators, image identities, generated configurations, independent verification and peer review are in the stage-local results directory. The reproduction instructions cover the private host setup and individual commands. Absolute wait values describe the selected on-chip AHB RAM model and its cacheable path. Physical DRAM timing, achieved frequency, and prefetch efficacy require separate evidence.

## Fixed-cohort sensitivity

All 16 nominal inferences and the independent repeat passed the oracle and retirement gates. Each simulated inference contributes 64 matched unit windows. The 20-cycle mixed 16 KiB repeat reproduced every invocation and unit event, all custom counters and all 1,000 output bytes.

| Program and D-cache | Retirements | L=0 cycles | L=5 cycles | L=10 cycles | L=20 cycles | L=20 / L=0 |
|---|---:|---:|---:|---:|---:|---:|
| B1 scalar, 16 KiB | 1,576,585,275 | 1,679,179,098 | 1,811,893,374 | 1,944,729,654 | 2,210,402,214 | 1.316× |
| Original X5, 16 KiB | 167,729,178 | 239,303,116 | 362,358,878 | 485,528,758 | 731,868,518 | 3.058× |
| Mixed X5, 16 KiB | 166,985,509 | 228,185,786 | 311,162,062 | 394,253,502 | 560,436,382 | 2.456× |
| Mixed X5, 64 KiB | 166,985,509 | 219,802,800 | 269,084,769 | 318,479,569 | 417,269,169 | 1.898× |

The observed B1/original X5 speedup at the same per-beat wait was 7.017× at L=0, 5.000× at L=5, 4.005× at L=10, 3.020× at L=20. Raising L from 0 to 20 increased scalar B1 cycles by 531,223,116 (1.316×) and original X5 cycles by 492,565,402 (3.058×). Each extra RAM wait therefore consumes a larger share of the shorter X5 inference. B1 and X5 hold cache geometry, memory model and workload semantics fixed. The software image and the ISA extension hardware differ.

At L=20, switching from original to mixed tiling on the same 16 KiB hardware saved 171,432,136 cycles (1.306×). Keeping the mixed ELF fixed and increasing D-cache capacity from 16 to 64 KiB saved 143,167,213 cycles (1.343×), versus 8,382,986 cycles at L=0 (1.038×).

## Exposed waits and finite differences

Each slope divides the change in full invocation cycles by the number of additional modeled wait edges per accepted RAM beat. The table shows the observed slope in millions of invocation cycles per extra wait edge and the absolute accepted bus traffic at L=20.

| Program and D-cache | L=0→5 slope (M) | L=5→10 slope (M) | L=10→20 slope (M) | L=20 read beats | L=20 write beats | L=20 D-cache blocking edges |
|---|---:|---:|---:|---:|---:|---:|
| B1 scalar, 16 KiB | 26.542855 | 26.567256 | 26.567256 | 25,587,136 | 980,120 | 564,188,306 |
| Original X5, 16 KiB | 24.611152 | 24.633976 | 24.633976 | 23,718,888 | 915,088 | 523,182,342 |
| Mixed X5, 16 KiB | 16.595255 | 16.618288 | 16.618288 | 15,696,616 | 921,672 | 352,850,722 |
| Mixed X5, 64 KiB | 9.856394 | 9.878960 | 9.878960 | 8,975,408 | 903,552 | 209,653,590 |

At each of the 12 positive fixed-cohort points, the observed RAM wait edges equal the configured delay multiplied by all accepted read and write beats in the invocation. Within each fixed ELF/geometry, all four waits produced identical counts for `d_read_fills`, `d_write_fills`, `d_writebacks`, `i_fills`, `ahb_read_beats`, `ahb_write_beats`, `load_use`, `store_load_interlock`.

Across the four rows, the largest absolute difference between the L=5→10 and L=10→20 slopes was 0.0 invocation cycles per extra wait edge. The corresponding largest difference between the L=0→5 and L=5→10 slopes was 24,400.8. The zero-delay boundary includes pre-existing RAM write-to-read waits, some of which overlap the first positive configured delay.

For the mixed 16 KiB ELF, the observer measured 332,365,760 RAM wait edges at L=20, while the CPU counted 352,850,722 D-cache blocking edges, 4,969,094 IFU wait edges and 29,865,484 load-use interlocks. The 64 KiB version encountered 197,579,200 RAM wait edges with the same retired instruction sequence. These counters have distinct boundaries. The mutually exclusive no-retirement partition remains available per unit and invocation in the CSVs.

## Operator sensitivity

Family rows sum disjoint complete operators in their original execution order. The invocation residual contains caller work outside those windows. Differences below are the change from L=0 to L=20 for each family on the same mixed ELF.

| Family | 16 KiB additional cycles | 16 KiB slowdown | 64 KiB additional cycles | 64 KiB slowdown |
|---|---:|---:|---:|---:|
| pointwise | 196,085,947 | 2.445× | 151,153,199 | 2.137× |
| depthwise | 127,095,891 | 2.808× | 37,442,451 | 1.578× |
| fully_connected | 3,218,863 | 1.434× | 3,216,943 | 1.434× |
| stem | 2,516,622 | 1.245× | 2,486,811 | 1.242× |
| add | 2,002,154 | 1.544× | 1,784,538 | 1.487× |
| boundary | 1,147,919 | 7.193× | 1,208,975 | 7.403× |
| global_average | 170,386 | 1.596× | 160,638 | 1.563× |
| softmax | 10,256 | 1.032× | 10,256 | 1.032× |
| invocation residual | 2,558 | 7.749× | 2,558 | 7.749× |
| reshape_view | 0 | 1.000× | 0 | 1.000× |

Pointwise and depthwise operators together account for 97.3% of the mixed 16 KiB inference’s additional cycles. At 64 KiB their contributions are 151,153,199 and 37,442,451 cycles, respectively. An address-stream study should start with these operators and retain separate results for each geometry.

## Recommendation

Retain the frozen mixed ELF as the independent latency reference and compare scheduled software against it at the same cache and wait. At longer modeled waits, less line traffic has a substantially larger measured payoff. A later prefetch experiment is justified if address-stream measurements first demonstrate predictable lines early enough to hide latency. Measure accuracy, coverage, additional traffic, area and timing against both the 16 and 64 KiB controls. The current runs quantify exposed waits. Prefetch behavior and physical DRAM timing require separate measurements.

The absolute-cycle and slowdown figure, same-delay B1 speedup, overlapping counters, bus traffic and family curves are archived as PDF, SVG and PNG under the Stage 7 results directory. The exact machine-readable contrasts are in `matched_contrasts.csv`. The independent peer verdict and repeat are in `tests/` and `run_index.json`.
