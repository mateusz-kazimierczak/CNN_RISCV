# Stage 9 scheduled cache matrix

The scheduled mixed ELF at 8 KiB took **212,772,128 cycles** at zero added RAM wait. It saved 22,076,504 cycles (9.400%) relative to frozen mixed at the same capacity. Compared with scheduled 16 KiB, it took 3.08% more cycles and delivered **1.19661×** the conditional throughput per area at the common 25 ns target.

| Additional wait cycles per RAM beat | Scheduled 8 KiB cycles | Scheduled 16 KiB cycles | 8 KiB relative throughput per area |
|---:|---:|---:|---:|
| 0 | 212,772,128 | 206,417,543 | 1.196610× |
| 5 | 321,353,123 | 289,389,428 | 1.110762× |
| 10 | 430,070,203 | 372,476,188 | 1.068267× |
| 20 | 647,504,363 | 538,649,708 | 1.026088× |

The 8 KiB core retains a throughput-per-area lead across the four sampled delays. Its break-even time at zero added wait is 254,605,221 cycles. The 16 KiB core offers lower inference latency at every sampled wait. Both execute the same scheduled ELF. The 8 KiB results retain 165,948,342 retirements and 20,653,856 AHB read beats across the sweep. The 20-wait point is near the area-efficiency crossover and has an independent repeat in the queue.

All 32 directed fixtures passed local verification across 8 and 32 KiB at the four delays. The four 8 KiB nominal inferences match the independent Spike counts across all 64 operator windows and the canonical 1,000 output bytes. The 32 KiB zero-wait run also verified at 203,258,059 cycles, with 13,172,504 accepted AHB read beats. The remaining 32 KiB runs and 8 KiB repeats are still in progress. [Evidence](../../results/experiments/post-x5/stage-9/) · [Reproduction](stage-9-reproduction.md)

The course-network synthesis runs are deferred. The 32 KiB geometry is awaiting a qualified mapped checkpoint. The prior 64 KiB run failed electrical closure. [Prior synthesis and recovery procedure](stage-8-reproduction.md)
