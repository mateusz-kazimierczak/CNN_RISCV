# Post-X5 Synopsys synthesis results

The December 4–5, 2026 run on `ws24` qualified **X4 with a 32 KiB D-cache at 25 ns**. Design Compiler measured **6,012,997.61 mapped cell-area units** and **+0.045687 ns setup slack**. The final checkpoint passed an independent reload. Of the six tighter-clock trials, five failed timing closure and one stopped at the file-size limit. **25 ns is the only common qualified clock tested for B0 16 KiB, X4 8 KiB and X4 16 KiB.** [Run receipts and measurements](../../results/experiments/post-x5/synthesis-follow-up.json)

## Experimental setup

The standard-cell runs used Synopsys Design Compiler X-2025.06 with SAED32 RVT at TT, 1.05 V and 25 °C. The core boundary, 16 KiB I-cache, four-way cache associativity, 64-byte lines, clock uncertainty, I/O delays and standard-cell memory mapping (`USE_SRAM=0`) followed Stage 8. The 22.5 ns and 20 ns configurations changed the period from the corresponding 25 ns control. Submitted source hashes, worker checksum logs and normalized library reports matched the archived inputs. X4 identifies the synthesized hardware used for X5 execution. [Stage 8 methods](stage-8-reproduction.md) · [Workstation queue](stages-9-12-deferred-synthesis.md#workstation-handoff)

## Qualified 32 KiB result

The 32 KiB netlist contained **1,601,913 mapped cells** with zero blackboxes and zero reported constraint violations. The longest setup path ran from `dut/ieu/c/BaseRdWReg/q_reg[1]` to `dut/priv.priv/csr/counters/HPMCOUNTER_REGW_reg[24][63]`. The reported arrival and required times were 24.8216 ns and 24.8673 ns. The independent reload reproduced area and slack, preserved the final DDC hash and reproduced all 701 serialized SDC commands. Those commands also matched the archived X4 25 ns control. [32 KiB job and reload receipt](../../results/experiments/post-x5/synthesis-follow-up.json)

| Qualified 25 ns configuration | Mapped cell area | Setup slack (ns) |
|---|---:|---:|
| B0, 16 KiB | 4,338,801.61 | +0.000069 |
| X4, 8 KiB | 3,543,568.24 | +0.524025 |
| X4, 16 KiB | 4,370,805.71 | +0.510475 |
| X4, 32 KiB | **6,012,997.61** | **+0.045687** |

Area is the pre-placement library cell area. Slack is the constrained pre-layout setup margin at the stated target. [Archived 25 ns controls](../../results/experiments/post-x5/stage-8/cache_synthesis.csv)

## Tighter-clock trials

| Configuration | Target (ns) | Worst setup slack (ns) | Violating setup paths | Outcome | Job ID |
|---|---:|---:|---:|---|---|
| B0, 16 KiB | 22.5 | −0.06 | 69 | Timing closure failed | `20261204T134901Z-aca9d44d64be` |
| X4, 8 KiB | 22.5 | −0.07 | 66 | Timing closure failed | `20261204T134901Z-a24bf6c523c7` |
| X4, 16 KiB | 22.5 | −0.12 | 67 | Timing closure failed | `20261204T134901Z-df1c50d4873a` |
| B0, 16 KiB | 20 | −2.46 | 261 | Timing closure failed | `20261204T135013Z-cb4d8f050f64` |
| X4, 8 KiB | 20 | −2.51 | 4,609 | Timing closure failed | `20261204T135016Z-ea2550e6f73f` |
| X4, 16 KiB | 20 | — | — | File-size limit during report generation | `20261204T135019Z-a5384f0e0588` |

The five timing failures had zero reported maximum-capacitance and maximum-transition violations. Each retained its post-cleanup `15-drc` checkpoint. The X4 16 KiB trial at 20 ns retained its `10-mapped` checkpoint. Its log records a file-size termination, and the partial `constraints_before_cleanup.rpt` stopped at exactly 1 GiB. Final slack and closure are undetermined for that run. [Failure classifications and checkpoint hashes](../../results/experiments/post-x5/synthesis-follow-up.json)

## Cache capacity trade-off at 25 ns

The table joins the qualified area to the same scheduled X5 executable at every capacity. The 32 KiB synthesis configuration hash matches the zero-wait RTL configuration. The 5, 10 and 20-wait configurations change only the testbench RAM latency parameter in that header. Throughput per area is `1 / (25 ns × inference cycles × mapped area)` and is normalized to 16 KiB at each wait setting. [Scheduled RTL matrix](../../results/experiments/post-x5/stage-9/scheduled_cache_matrix.csv) · [Joined data](../../results/experiments/post-x5/synthesis-follow-up.json)

| Added wait cycles per beat | 8 KiB cycles | 16 KiB cycles | 32 KiB cycles | 32 KiB cycle reduction vs 16 KiB | 8 KiB throughput/area vs 16 KiB | 32 KiB throughput/area vs 16 KiB |
|---:|---:|---:|---:|---:|---:|---:|
| 0 | 212,772,128 | 206,417,543 | 203,258,059 | 1.53% | 1.197× | 0.738× |
| 5 | 321,353,123 | 289,389,428 | 273,547,228 | 5.47% | 1.111× | 0.769× |
| 10 | 430,070,203 | 372,476,188 | 343,949,828 | 7.66% | 1.068× | 0.787× |
| 20 | 647,504,363 | 538,649,708 | 484,755,028 | 10.01% | 1.026× | 0.808× |

Among synthesis-qualified capacities with this executable, **32 KiB had the lowest cycle count** at every tested wait. Its area was **37.57% above 16 KiB**, so **8 KiB delivered the best throughput per area** throughout the sweep. With the later combined software policy, the qualified 16 KiB run reached 196,070,224 cycles at zero added wait. The combined policy has been measured at 8 and 16 KiB. [Combined policy results](stages-9-12-integrated.md)

## Run records and remaining work

The workstation queue completed on **December 5 at 19:09 Taipei time**. The seven synthesis workers occupied about **21 h 33 min** in total, plus the independent 32 KiB reload. The queue manifest and logs are under `$HOME/synthesis_jobs/final-9-12-ws24-a01`. The 32 KiB job is `20261204T133323Z-eefc9a635074`. The local receipt records job IDs, report hashes, checkpoint hashes, worker times and the cache-area join. [Machine-readable receipt](../../results/experiments/post-x5/synthesis-follow-up.json)

The 64 KiB geometry still has its earlier electrical-closure failure. SRAM mapping remains pending a compatible tag-memory composition and functional checks. [64 KiB diagnostics and SRAM prerequisites](stages-9-12-deferred-synthesis.md#64-kib-electrical-diagnosis)
