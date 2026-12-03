# Stage 11 pointwise macro blocking and Wally traces

The two-level loop uses the frozen S3/S4 register schedule and completes each output reduction before storing it. On the 16 KiB replay geometry, 32-pixel by 32-output-channel blocks improved nodes 32 and 36 by **9.04% and 9.03%**, respectively. Those were the only blocks advanced. Five other nodes kept their original loop order. Node 20 illustrates the screening tradeoff. Its smaller block cut AHB reads from 113,432 to 40,208 beats and increased cycles from 1,159,198 to 1,231,998. [Complete replay matrix](../../results/experiments/post-x5/stage-11/macro_screen.csv) · [Frozen macro policy](../../results/experiments/post-x5/stage-11/selection.json)

The controlled full-model measurements use the same newly linked ELF at 8 and 16 KiB, with zero and 20 added RAM wait cycles per beat. Every run has its own independent Spike counters, linked operator map and exact oracle comparison. At 16 KiB with zero added wait, the selected policy ran in **205,632,639 cycles** versus 206,417,543 in the matched control (0.38% fewer). Accepted read beats fell from 15,697,072 to 14,838,192 (5.47%) and D-cache blocking fell from 20,693,771 to 19,628,989. At 8 KiB with zero added wait, the policy took **212,254,152 cycles** versus 212,772,128 in the matched control (0.24% fewer). It removed 671,128 accepted read beats (3.25%). Both zero-wait inferences passed their independent Spike and complete oracle checks. At 16 KiB with 20 added waits, the same ELF took **520,813,294 cycles** versus 538,649,708 for the control (3.31% fewer). The read-beat reduction stayed at 858,880. At 8 KiB with 20 added waits, it took **634,276,701 cycles** versus 647,504,363 (2.04% fewer). Full coverage and output verification passed in all four cells. The ELF retained exactly 166,147,174 instructions at both capacities and both delays. [Matched full-inference counters](../../results/experiments/post-x5/stage-11/full_cache_comparison.csv)

## Address-stream evidence

The passive trace instrumentation reproduced the Stage 6 scheduled 16 KiB event file byte-for-byte. Reading each warm cache snapshot and replaying pinned Wally's four-way tree PLRU predicted the hit or miss and selected way for **6,192,670** accesses with zero disagreements. The three detailed windows were complete. The remaining windows used bounded prefixes. Weight misses accounted for 86.9% and 94.9% of demand misses in pointwise nodes 36 and 58. Depthwise node 37 split a larger miss stream across inputs (37.9%), weights (37.9%) and its descriptor/bias region (22.2%). [Trace manifest and grouped counts](../../results/experiments/post-x5/stage-11/trace/)

| Node | Demand misses | Policy | Issued lines | Predicted miss coverage | Coverage with an 8-cycle idle RAM span | Coverage with a 168-cycle idle RAM span |
|---:|---:|---|---:|---:|---:|---:|
| 36 | 66,252 | Next line | 55,722 | 55,473 | 47,220 | 36 |
| 36 | 66,252 | Per-PC stride | 14,323 | 14,223 | 14,223 | 52 |
| 37 | 113,666 | Next line | 110,813 | 16,603 | 16,603 | 16,045 |
| 37 | 113,666 | Per-PC stride | 76,387 | 23,828 | 23,828 | 19,612 |
| 58 | 87,628 | Next line | 78,207 | 77,912 | 77,911 | 4 |
| 58 | 87,628 | Per-PC stride | 54,170 | 50,975 | 50,975 | 1 |

The next-line policy triggers after a load miss. The stride policy triggers when a PC repeats a nonzero line stride. Each policy tracks up to four pending or retained lines. A line counts toward the idle-span columns only if there is a long enough RAM-free interval between prediction and demand in the original zero-wait trace. Each prediction checks its interval independently. These are optimistic coverage counts at two assumed transfer durations. They do not model bus arbitration with overlapping prefetches, changes in demand timing, or measured speedups at positive delay. An idealized four-line victim buffer covered just 17, 250 and 27 misses in nodes 36, 37 and 58.

![Demand misses and bounded prefetch coverage](../../results/experiments/post-x5/stage-11/trace-prefetch-bounds.png)

[Reproduction and raw trace recovery](stage-11-reproduction.md)
