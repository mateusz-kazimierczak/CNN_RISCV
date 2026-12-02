# Stage 7. External-memory latency sensitivity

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

The complete raw data, normalization denominators, image identities, generated configurations, independent verification and peer review are in the stage-local results directory. The reproduction instructions cover the private host setup and individual commands. Absolute wait values describe the selected on-chip AHB RAM model and its cacheable path. Physical DRAM timing, achieved frequency, and prefetch efficacy require separate evidence.
