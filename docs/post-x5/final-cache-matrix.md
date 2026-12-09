# Final combined X5 cache matrix

**32 KiB minimized inference cycles at every sampled wait.** It reached **192,839,416 cycles** at zero added wait and **456,202,223 cycles** at +20. **8 KiB led in throughput per mapped area** at all four waits. Its lead over 16 KiB narrowed from **19.13%** at zero wait to **0.087%** at +20.

This experiment extends the accepted combined software policy across the three synthesis-qualified D-cache capacities. The source revision is `6c02ea99b0e2d6b1e4b42ddbc3229bf76cf42ce0`. The canonical seed-1 export used ELF `6b23041942380b9bd23f5b8f8150048a6ecc18256d01e81ae9ed5bb1ade1bb23` and independent Spike capture `59800125c8d27e38e98a560e744dbeb6cb8a84e8d0b42eeca4a7dcde1508fae9`. The scheduled comparison uses the same capacity and wait setting in each cell. [Frozen inputs and measurements](../../results/experiments/post-x5/final-cache-matrix/manifest.json)

## Controls and qualification

The runs use X4 hardware from CV-Wally `712ee9719467e9e9987cebd55926ae8e01b08770` with a fixed 16 KiB I-cache and 8, 16 or 32 KiB D-cache. Both caches have four ways and 64-byte lines. The simulation adds 0, 5, 10 or 20 wait cycles per AHB beat. The existing directed fixtures check cache fills, dirty writeback, bus handshakes and the actual wait schedule. The two policy ELFs share the canonical input and timed invocation boundary. [Verification receipts](../../results/experiments/post-x5/final-cache-matrix/verification.json)

The common 25 ns constraint is a qualified pre-layout target. The mapped area includes standard-cell cache storage. At that target, conditional inference time is `25 ns × cycles`. Conditional throughput per area divides the reciprocal of that time by mapped cell area. The 8, 16 and 32 KiB area inputs are **3,543,568.242297**, **4,370,805.708606** and **6,012,997.606676**, respectively. The 32 KiB result comes from the Synopsys follow-up and passed independent checkpoint reload. The 64 KiB design remains outside the qualified matrix after its electrical-closure failure. [Matched area and geometry receipts](../../results/experiments/post-x5/final-cache-matrix/area_join.json) · [Synthesis follow-up](synopsys-follow-up.md)

## Matched inference results

Each pair gives scheduled control cycles → combined cycles.

| Added wait per beat | 8 KiB | 16 KiB | 32 KiB |
|---:|---:|---:|---:|
| 0 | 212,772,128 → **203,002,550** | 206,417,543 → **196,070,224** | 203,258,059 → **192,839,416** |
| 5 | 321,353,123 → **309,692,713** | 289,389,428 → **274,807,019** | 273,547,228 → **258,594,863** |
| 10 | 430,070,203 → **416,526,913** | 372,476,188 → **353,659,619** | 343,949,828 → **324,463,983** |
| 20 | 647,504,363 → **630,195,313** | 538,649,708 → **511,364,819** | 484,755,028 → **456,202,223** |

The combined policy saved cycles in every cell. At 32 KiB the reductions versus scheduled were **5.13%, 5.47%, 5.67% and 5.89%**, in ascending wait order. The 32 KiB configuration improves on the prior 16 KiB combined latency by **1.65%** at zero wait, about **81 ms** at the common target. At +20 it saves **10.79%**, about **1.38 s**. At zero wait, the cycle speedups at 32 KiB were **27.989×** over B0 and **8.708×** over B1. The corresponding B0/B1 speedups were **26.588×/8.272×** at 8 KiB and **27.528×/8.564×** at 16 KiB. [Full cycle and counter table](../../results/experiments/post-x5/final-cache-matrix/combined_cache_matrix.csv) · [Historical B0 and B1](../../results/cvw/baseline/summary.json)

![Measured combined-policy inference cycles at each wait](../../results/experiments/post-x5/final-cache-matrix/figures/cycles-vs-wait.png)

## Qualified area trade-off

| Added wait per beat | 8 KiB throughput/area | 16 KiB throughput/area | 32 KiB throughput/area | Lowest cycles | Highest throughput/area |
|---:|---:|---:|---:|---:|---:|
| 0 | 1.191327× | 1.000000× | 0.739071× | 32 KiB | 8 KiB |
| 5 | 1.094504× | 1.000000× | 0.772464× | 32 KiB | 8 KiB |
| 10 | 1.047281× | 1.000000× | 0.792300× | 32 KiB | 8 KiB |
| 20 | 1.000867× | 1.000000× | 0.814787× | 32 KiB | 8 KiB |

Throughput per area is relative to combined 16 KiB at each wait. At zero wait, the combined 8 KiB point also delivers **1.45401×** the throughput per area of the original X5 16 KiB zero-wait reference at the common 25 ns target. The 8 and 16 KiB points are nearly tied on that metric at +20. The four samples show a narrowing lead. At each sampled wait, all three capacities are nondominated in `(cycles, mapped area)`. The 16 KiB remains the middle point in both area and latency. [Pareto and winner data](../../results/experiments/post-x5/final-cache-matrix/pareto.csv)

![Throughput per area relative to combined 16 KiB](../../results/experiments/post-x5/final-cache-matrix/figures/efficiency-vs-wait.png)

![Qualified latency–area frontier at zero and 20 added waits](../../results/experiments/post-x5/final-cache-matrix/figures/latency-area-frontier.png)

## Memory traffic and D-cache blocking

Within each geometry and policy, read and write beat totals were identical across the four wait settings. Reads fell for all three capacities and writes rose by 63,344, 6,760 and 1,912 beats at 8, 16 and 32 KiB, respectively.

| D-cache | Scheduled → combined read beats | Read reduction | Scheduled → combined write beats |
|---:|---:|---:|---:|
| 8 KiB | 20,653,856 → 20,213,936 | 2.13% | 1,089,560 → 1,152,904 |
| 16 KiB | 15,697,072 → 14,843,480 | 5.44% | 920,280 → 927,040 |
| 32 KiB | 13,172,504 → 12,263,896 | 6.90% | 908,016 → 909,928 |

| Added wait per beat | D-cache wait cycles saved at 8 KiB | At 16 KiB | At 32 KiB |
|---:|---:|---:|---:|
| 0 | 478,144 | 1,057,742 | 1,132,974 |
| 5 | 2,369,102 | 5,292,907 | 5,666,853 |
| 10 | 4,252,142 | 9,527,227 | 10,200,493 |
| 20 | 8,018,222 | 17,995,867 | 19,267,773 |

At 32 KiB, the policy saved **908,608 read beats** and reduced D-cache wait by about **6.45%** at both endpoints. The table gives counter differences. Stall and activity counters can overlap. [Per-cell traffic and CPI](../../results/experiments/post-x5/final-cache-matrix/combined_cache_matrix.csv)

## Verification and reproduction

All **12 nominal cells passed**, including four archived cells and eight new ones. Each accepted cell compares all 1,000 output bytes and all 64 operator retirement windows against the independent reference. Each run retired 159,899,002 instructions and matched the ELF's custom-instruction and accumulator-bank counters. The positive-wait cells verify the observed wait edges as the configured wait multiplied by accepted read plus write beats. The 32 KiB repeats at zero and +20 waits and the archived 16 KiB zero-wait repeat matched their own full event files, output bytes and both custom counter files byte-for-byte. [Verification and repeat hashes](../../results/experiments/post-x5/final-cache-matrix/verification.json)

The first detached launch was interrupted when WSL shut down. Three attempt records are retained in the infrastructure archive. The fresh foreground run reused the verified simulator hashes and completed the matrix and repeats. The six focused tests and five existing Stage 7 tests passed. The legacy four-cell collector reproduced its published data byte-for-byte, and all 3,097 historical checksum entries matched. Two subsequent analysis runs reproduced the five data files and all nine figure files byte-for-byte. [Collector tests](../../results/experiments/post-x5/final-cache-matrix/collector-tests.log) · [Determinism check](../../results/experiments/post-x5/final-cache-matrix/determinism-check.log) · [Reproduction instructions](final-cache-matrix-reproduction.md)
