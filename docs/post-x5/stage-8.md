# Stage 8 · Matched cache synthesis and area

## Independent cohort

At the first reviewed checkpoint, Stage 8 is **PARTIAL**. The 25 ns B0/16 KiB and X4/16 KiB controls pass. The 8 KiB X4 job reached native pre-delay checkpoint on ws24 and continues mapping. The 64 and 32 KiB inputs are verified and queued, followed by the conditional 22.5 and 20 ns clock sweep. Stage 2's course-access failure remains historical. Fresh ws24 authentication, group, library and version checks and a full registered-adder mapping, electrical closure and fetch all passed on 2026-12-02. The smoke reports 440.431557 area units and +21.0129 ns setup slack. All 37 local CAD workflow tests passed with the pinned Wally dependency present.

Read the [geometry-indexed matrix](../../results/experiments/post-x5/stage-8/cache_synthesis.csv) for the verified measurements and job IDs at this checkpoint. The historical B0 job is a DRC-only continuation of the original mapping. X4 and the new cache candidates use fresh mappings followed by the same final incremental DRC policy. Each candidate passes the same strict closure gate and independent DDC reload before admission.

## Hardware and controls

The top is `wallypipelinedcorewrapper`, with the 16 KiB I-cache, four ways and 64 B lines in both caches, branch prediction, and standard-cell-mapped arrays. The CAD package excludes external RAM, testbench, performance monitors and latency injection. Every original source/header byte matches the accepted hardware job's input manifest. X4 and X5 share the implementation. For each X4 capacity, only `DCACHE_WAYSIZEINBYTES` changes, giving 32, 64, 128 or 256 sets at 8, 16, 32 or 64 KiB. The header and selected core changes match the executed Stage 2 RTL receipt for each geometry.

The matched setup uses DC X-2025.06, SAED32 RVT TT/1.05 V/25°C, 25 ns, 0.1 ns clock uncertainty, 1 ns input/output delays, a reset false path, DFF drive/load and the professor's fanout and compile policy. The primary historical pair has 701 identical SDC commands. The final checkpoint is reloaded in a new DC process, checked for design/link/blackbox, electrical and timing closure, and compared against original checkpoint hash, SDC, area and setup slack. The documented TIM-134 high-fanout timing-model warning remains a pre-layout limitation. Clock periods are hypotheses for pre-layout closure; this experiment measures neither post-route frequency nor power.

## Matched historical breakdown

| 16 KiB design | Mapped area | Slack at 25 ns | I-cache + D-cache share | Area excluding data/tag memory subtrees |
|---|---:|---:|---:|---:|
| B0, used by B1 | 4,338,801.608518 | +0.0000686646 ns | 76.8076% | 1,047,793.545918 |
| X4, used by X5 | 4,370,805.708606 | +0.510475 ns | 76.2433% | 1,079,936.916706 |

The X4 increase over B0 is 32,004.100088 units, or **0.737625%** of the mapped whole core. With exactly the same forty data/tag-memory instance paths excluded on both sides, the increase is 32,143.370788 units, or **3.067720%** of the B0 remainder. This attribution retains cache control, replacement, bus interfaces and the predictor. Replacing those memories with SRAM macros would require a separate implementation and measurement.

The disjoint partition uses DC's global inclusive area at the following paths.

| Partition | Contribution |
|---|---|
| I-cache | `dut/ifu/bus.icache.icache`, including tag and data memories, controller and replacement logic |
| D-cache | `dut/lsu/bus.dcache.dcache`, on the same basis |
| Branch predictor | `dut/ifu/bpred.bpred`, including its prediction tables |
| Integer register file | `dut/ieu/dp/regf` |
| Depthwise bank | `dut/ieu/dp/xdwmac8gen.bank` on X4, including its dedicated module logic. Shared products belong to the execute group. |
| Integer execute, control and MDU | `dut/ieu` plus `dut/mdu.mdu`, less the named register file and bank subtrees |
| Remaining logic | Whole-core area less the preceding contributions, including wrapper, AHB interfaces, other IFU/LSU logic, CSRs and unassigned glue |

The memory-only exclusion separately sums each cache's four `CacheWays[i]/CacheTagMem` roots and sixteen `CacheWays[i]/word[j].wordram.CacheDataMem` roots. Each root includes its own local addressing/mux implementation. B independently reclassified local hierarchy contributions and matched all disjoint groups to within 0.0029 units of DC's rounded hierarchy columns. The highest-delay path ends at performance-counter bit 63 in both historical designs. Its source is `RdMReg/q_reg[1]` on B0 and `BaseRdWReg/q_reg[0]` on X4. See the [independent controls review](../../results/experiments/post-x5/stage-8/receipts/stage8-controls-by-stage6.json) and [area partition](../../results/experiments/post-x5/stage-8/area_breakdown.csv).

## Performance and area at the common clock

Original X5 falls from 239,303,116 cycles at 16 KiB to 227,859,751 at 64 KiB, a 1.050221× speedup. The break-even whole-core **64/16 area ratio is 1.050221** when original 2×4 software runs on both. Against 16 KiB mixed at 228,185,786 cycles, the **64 KiB original break-even ratio is only 1.001431**. The latter is a whole-design policy comparison because both software and capacity vary. Both thresholds use measured cycles and leave the larger cache's cost as an open measurement. At one fixed 16 KiB geometry, Stage 4 mixed reaches **1.048721×** the throughput/area of original X5. B1 and 16 KiB mixed lie on the Pareto frontier of the independently costed historical rows. The separately reviewed scheduling candidate enters the integrated recommendation after the bridge.

Retain 16 KiB as the **costed reference** for this checkpoint. The production default remains original 2×4. Unqualified cache sizes have measured cycles and blank cost fields, and the small D-cache, fastest-cycle and best performance/area choices can differ. The [performance table](../../results/experiments/post-x5/stage-8/performance_area.csv) includes a separate B1/B0 normalization. Figures show [cycles and Pareto points](../../results/experiments/post-x5/stage-8/cycles-vs-area.pdf), [throughput per area](../../results/experiments/post-x5/stage-8/normalized-throughput-area.pdf) and [area composition](../../results/experiments/post-x5/stage-8/matched-area-composition.pdf).
