# RV64IMC post-X5 experiments, Stages 5–8

The fastest repeated RTL result was **198,024,445 cycles** with the scheduled mixed kernel and a 64 KiB D-cache. At the matched 25 ns synthesis target, that core failed electrical checks. For a timing- and electrically qualified performance configuration, select the **16 KiB scheduled mixed** kernel as an opt-in experiment. It ran in **206,417,543 cycles**, 13.74% fewer than production X5 on the same core. For maximum measured throughput per unit area among the qualified configurations, select **8 KiB with frozen mixed tiling**. Production X5 retains its original 2×4 policy and cache settings.

| Experiment | Status | Measured outcome |
|---|---|---|
| 5 · Cache and tiling | PASS | All 12 mandatory cells and both 64 KiB repeats verified. |
| 6 · Load scheduling | PASS | The selected 16 KiB schedule reproduced all event bytes on a second inference. |
| 7 · RAM wait | PASS | All 16 independent cells and the positive-delay repeat verified. |
| 8 · Matched synthesis | PARTIAL | 8 and 16 KiB qualified at 25 ns. The 64 KiB core failed electrical checks. Course-library access blocked the 32 KiB submission. |
| 9.2 · Combined cache and scheduling | PASS | Scheduled 64 KiB primary and repeat agreed across all operator windows. |
| 9.3 · Combined latency | PASS | All eight scheduled 16/64 KiB cells and the 64 KiB positive-delay repeat verified. |
| 9.4 · Combined area and performance | PARTIAL | Nine of 16 RTL rows have a qualified matching cost. The other seven retain cycles only. |

## Cache capacity and frozen tiling

| D-cache | Original 2×4 | Global 4×2 | Frozen mixed |
|---:|---:|---:|---:|
| 8 KiB | 246,523,716 | 235,155,977 | 234,848,632 |
| 16 KiB | 239,303,116 | 228,842,810 | 228,185,786 |
| 32 KiB | 235,697,226 | 225,651,059 | 225,002,978 |
| 64 KiB | 227,859,751 | 220,419,171 | **219,802,800** |

Each value is measured full-inference RTL cycles with a fixed 16 KiB I-cache and zero additional RAM wait. The fresh mixed 16 KiB control reproduced every Stage 4 event. The mixed and global 64 KiB repeats reproduced both complete event streams. Raising capacity from 16 to 64 KiB saved 11,443,365 cycles on original X5 and 8,382,986 on frozen mixed. Adding the separate software and cache savings would overstate the combined saving by 3,060,379 cycles. Frozen mixed tiling on 16 KiB finished within 326,035 cycles (0.143%) of original X5 on 64 KiB. [Stage 5 report](stage-5.md) · [Raw matrix and counters](../../results/experiments/post-x5/stage-5/joint_cache_tiling.csv) · [Reciprocal review](../../results/experiments/post-x5/stage-5/review.md)

### Scheduling on the 16 KiB reference

The replay-selected schedule took **206,417,543 cycles** on each of two full inferences. It saved 21,768,243 cycles (9.54%, 1.105×) against frozen mixed tiling on the identical 16 KiB hardware. Global S4 took 206,780,131 cycles. The selected policy used ordered aligned loads on 18 nodes and two-group unrolling on 14. All 32 nodes kept their Stage 4 tile shapes.

Load-use interlocks fell from 29,865,484 to 8,672,736. Dynamic retirements fell by 1,037,167 even though memory instructions increased by 98,832 and linked text grew by 352 bytes. D-cache blocking fell by only 1,120 cycles, from 20,694,891 to 20,693,771. These event counters can overlap. The full invocation and every one of its 64 operator windows had identical event bytes on the repeat. The independent reviewer checked the executable against two Spike captures and 130 guarded replay windows. [Stage 6 report](stage-6.md) · [Raw full-model comparison](../../results/experiments/post-x5/stage-6/full_model_comparison.csv) · [Peer review](../../results/experiments/post-x5/stage-6/reviews/stage-6-by-stage-8.json)

## Combined cache and scheduling measurement

| Mixed tile map | 16 KiB | 64 KiB | Cycles saved by increasing capacity |
|---|---:|---:|---:|
| Frozen schedule | 228,185,786 | 219,802,800 | 8,382,986 |
| Replay-selected schedule | 206,417,543 | **198,024,445** | 8,393,098 |
| Cycles saved by scheduling | 21,768,243 | 21,778,355 | |

Both 64 KiB runs took 198,024,445 cycles with byte-identical event files across the full inference and every operator window. The same scheduled ELF retired 165,948,342 instructions at both capacities. At 64 KiB, it saved 41,278,671 cycles against original X5 on 16 KiB (17.25%, 1.20845×). Relative to frozen mixed on 16 KiB, the measured joint saving exceeded the sum of the two separate savings by 10,112 cycles. This interaction uses the frozen mixed reference. The 3,060,379-cycle interaction in Stage 5 uses original 2×4 as its reference and compares different tile policies.

At fixed scheduling, increasing capacity reduced D-cache blocking by 8,401,834 cycles and AHB read beats by 6,713,240. The load-use count was identical. At fixed 64 KiB, scheduling removed 21,192,748 load-use interlocks while D-cache blocking increased by 9,883 cycles. The small and large candidates share the frozen Stage 4 tile map on all 32 pointwise nodes. [Matched counter differences](../../results/experiments/post-x5/integration-5-8/matched_comparisons.csv) · [Stage 5 specialist’s bridge review](../../results/experiments/post-x5/integration-5-8/reviews/stock-zero-review.md)

![Measured full-inference cycles across D-cache capacities](../../results/experiments/post-x5/integration-5-8/cache-and-scheduling.png)

## Sensitivity to additional RAM wait

| Full inference, RTL cycles | 0 cycles/beat | 5 cycles/beat | 10 cycles/beat | 20 cycles/beat |
|---|---:|---:|---:|---:|
| B1 scalar, 16 KiB | 1,679,179,098 | 1,811,893,374 | 1,944,729,654 | 2,210,402,214 |
| Original X5, 16 KiB | 239,303,116 | 362,358,878 | 485,528,758 | 731,868,518 |
| Frozen mixed, 16 KiB | 228,185,786 | 311,162,062 | 394,253,502 | 560,436,382 |
| Frozen mixed, 64 KiB | 219,802,800 | 269,084,769 | 318,479,569 | 417,269,169 |
| Scheduled mixed, 16 KiB | 206,417,543 | 289,389,428 | 372,476,188 | 538,649,708 |
| Scheduled mixed, 64 KiB | 198,024,445 | 247,346,179 | 296,780,619 | 395,649,499 |

The independent cohort reproduced the frozen mixed 16 KiB result at 20 added cycles per beat. A separate 64 KiB repeat of the scheduled ELF at the same delay reproduced all 395,649,499 cycles and the entire event file. Each program retained its own retirement counts across delays. Directed tests checked 9,984 accepted and completed RAM beats across 48 fixture runs, including dirty writebacks. At zero added delay the simulated single-port RAM can still insert a wait on read-after-write turnaround. [Fixtures and memory model](stage-7.md) · [Full measurements and normalization](../../results/experiments/post-x5/stage-7/memory_latency_sweep.csv)

Memory delay changes which optimization gives the larger return. On frozen mixed, 20 added cycles per beat increased full-inference cycles by 2.456× on 16 KiB and 1.898× on 64 KiB. For the **same scheduled ELF**, going from 16 to 64 KiB saved 143,000,209 cycles at 20 added waits, compared with 8,393,098 at zero. At 64 KiB and 20 added waits, scheduling still reduced cycles from 417,269,169 to 395,649,499. Compared at the same delay, the combined candidate ran 8.480× faster than B1 at zero added wait and 5.587× faster at 20. Prioritizing a prefetch experiment would require an address-stream study that demonstrates sufficient predictability. The present evidence measures exposed wait and traffic. [Scheduled latency bridge](../../results/experiments/post-x5/integration-5-8/latency-bridge/REPRODUCTION.md)

![Scheduled and frozen mixed software sensitivity at 16 and 64 KiB](../../results/experiments/post-x5/integration-5-8/scheduled-latency.png)

## Area and timing at 25 ns

All comparisons use the same standard-cell library and 25 ns constraints. Throughput per unit area is normalized to original X5 at 16 KiB. Both Pareto candidates used a 16 KiB I-cache, and their final checkpoints passed independent reload. Areas are Design Compiler cell-area units.

| Qualified Pareto candidate | RTL cycles | Whole-core area | Reload setup slack | Relative throughput per area |
|---|---:|---:|---:|---:|
| Frozen mixed, 8 KiB D-cache | 234,848,632 | 3,543,568.242297 | +0.524025 ns | **1.25684×** |
| Scheduled mixed, 16 KiB D-cache | 206,417,543 | 4,370,805.708606 | +0.510475 ns | **1.15932×** |

At 16 KiB, the whole-core area increment from B0 to X4 was 0.738%. Excluding the same 40 cache data and tag subtrees from each core yields areas of 1,047,793.545918 and 1,079,936.916706 respectively, a 3.068% increase. Software-only schedules use their measured hardware geometry. [Matched area components](../../results/experiments/post-x5/stage-8/array_exclusion.csv) · [All measured performance and qualified cost joins](../../results/experiments/post-x5/stage-8/performance_area.csv)

The 64 KiB run met setup timing with approximately +0.03 ns slack. After cleanup, 911 nets exceeded maximum capacitance and one exceeded maximum transition. The run exited before writing a final checkpoint. Its exploratory area is retained in the raw synthesis table and excluded from normalized throughput and Pareto calculations. At 32 KiB, preflight found that the course account lacked the required group and read access to the SAED32 RVT library. The 32 KiB core has RTL measurements only. The optional 22.5 and 20 ns sweeps required all primary 25 ns points to pass. Physical Fmax and power remain unmeasured. [Synthesis report and figures](stage-8.md) · [Qualification table](../../results/experiments/post-x5/stage-8/cache_synthesis.csv) · [Reproduction and access recovery](stage-8-reproduction.md)

## Alternatives and limits

The scheduling screen advanced S3 and S4. S1 and S2 each took more cycles than S3 and S4 in aggregate across the 13 pointwise windows. Global S4 finished 362,588 cycles behind the selected per-node policy on the full model. Node 58 illustrated why stack references alone could misrank schedules. Stage 5 kept the fixed factorial matrix and omitted the optional global and mixed 4 KiB points and geometry-specific replay. Stage 7 omitted an uncached alias test because the configured RAM and ROM are cacheable and the peripheral path is disabled. The historical zero-point Softmax diagnostic remains an expected failure. [Scheduling decisions](stage-6.md) · [Stage 5 run index](../../results/experiments/post-x5/stage-5/run_index.json) · [Stage 7 controls](stage-7.md)

## Experimental controls

The reference is production X5 at integrated Stages 1–4 revision `f189906926d1acc5fccc17016f5647647634f4c3`. Production X5 uses 2×4 pointwise tiling. The canonical seed-1 input digest is `656c4935ee43649bf2d57b7b82e4394ea1c9a528b6c0c63148b8c787362d976b`. Every admitted inference compared all 1,000 output bytes with the same oracle, SHA-256 `6df1afb3691f347c05e8e671989c0c2121a6a295ec52a38b11c1422db03e070e`. Measurement starts on committed invocation entry and ends immediately before the committed return site. Newly linked software is checked against its own independent Spike captures and 64 operator windows. Replay guided schedule selection. The full-inference comparisons use the measured RTL invocation. [Baseline manifest](../../results/experiments/post-x5/integration-5-8/baseline.json) · [Reproduction instructions](stages-5-8-reproduction.md)
