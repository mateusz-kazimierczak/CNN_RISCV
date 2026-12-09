# Stage 9 scheduled cache matrix

The scheduled mixed ELF at 8 KiB took **212,772,128 cycles** at zero added RAM wait. It saved 22,076,504 cycles (9.400%) relative to frozen mixed at the same capacity. Compared with scheduled 16 KiB, it took 3.08% more cycles and delivered **1.19661×** the conditional throughput per area at the common 25 ns target.

| Added RAM wait cycles per beat | 8 KiB cycles | 16 KiB cycles | 32 KiB cycles | 64 KiB cycles | 8 KiB throughput per area vs 16 KiB |
|---:|---:|---:|---:|---:|---:|
| 0 | 212,772,128 | 206,417,543 | 203,258,059 | 198,024,445 | 1.196610× |
| 5 | 321,353,123 | 289,389,428 | 273,547,228 | 247,346,179 | 1.110762× |
| 10 | 430,070,203 | 372,476,188 | 343,949,828 | 296,780,619 | 1.068267× |
| 20 | 647,504,363 | 538,649,708 | 484,755,028 | 395,649,499 | 1.026088× |

The 8 KiB core retains a throughput-per-area lead across the four sampled delays. Its break-even time at zero added wait is 254,605,221 cycles. The 16 KiB core offers lower inference latency at every sampled wait. Both execute the same scheduled ELF. The 8 KiB results retain 165,948,342 retirements and 20,653,856 AHB read beats across the sweep. The 20-wait point is near the area-efficiency crossover and reproduced on a second run.

Increasing from 16 to 32 KiB saved 3,159,484 cycles (1.53%) at zero added wait and 53,894,680 cycles (10.01%) at 20 waits. The 32 KiB scheduled ELF issued 13,172,504 AHB read beats at every delay. The larger capacities were faster across all four delays, with qualified cost available only for 8 and 16 KiB.

All 32 directed fixtures passed local verification across 8 and 32 KiB. The eight new nominal inferences match the independent Spike counts across all 64 operator windows and the canonical 1,000 output bytes. The zero-wait and highest-wait 8 KiB repeats matched complete event files, custom counters and output bytes. [Evidence](../../results/experiments/post-x5/stage-9/) · [Reproduction](stage-9-reproduction.md)

![Scheduled cache cycles and 25 ns throughput per area](../../results/experiments/post-x5/stage-9/scheduled-cache-matrix.png)

The course-network synthesis runs are deferred. The 32 KiB geometry is awaiting a qualified mapped checkpoint. The prior 64 KiB run failed electrical closure. [Deferred Synopsys run list](stages-9-12-deferred-synthesis.md)

**Follow-up.** The 32 KiB status above reflects the Stage 9 archive. A later Synopsys run qualified that geometry at 25 ns. The final cache study joins that area to measurements of the combined software policy. [32 KiB qualification](synopsys-follow-up.md) · [Final combined cache matrix](final-cache-matrix.md)
