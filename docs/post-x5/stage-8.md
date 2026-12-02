# Stage 8 · Matched cache synthesis and area

## Independent cohort

Stage 8 is **PARTIAL** at the 2026-12-02 22:13:29 UTC queue checkpoint. 3 of five required 25 ns hardware points have passed strict closure and final checkpoint reload. The fresh licensed registered-adder smoke measured 440.431557 area units and +21.0129 ns slack. All 37 synthesis workflow tests passed.

| Hardware | D-cache | Job state | Mapped area | Setup slack (ns) |
|---|---:|---|---:|---:|
| B0 | 16 KiB | Qualified | 4,338,801.608518 | +0.0000686646 |
| X4 | 16 KiB | Qualified | 4,370,805.708606 | +0.510475 |
| X4 | 8 KiB | Qualified | 3,543,568.242297 | +0.524025 |
| X4 | 64 KiB | Fail | — | — |
| X4 | 32 KiB | Blocked | — | — |

The [geometry-indexed matrix](../../results/experiments/post-x5/stage-8/cache_synthesis.csv) records exact hardware identities, arrival times and job IDs. The historical B0 job is a DRC-only continuation. X4 and new geometries use fresh mappings followed by the same final incremental DRC policy.

B independently confirmed the 64 KiB electrical failure, the 32 KiB access block at preflight, 16 software rows, nine qualified cost comparisons and six omitted clock trials for the frozen cohort. [Independent terminal review](../../results/experiments/post-x5/stage-8/receipts/stage8-64k-32k-terminal-review.json)

B independently verified the 8 KiB mapped netlist and final DDC evidence, all 701 SDC commands, hierarchy partition and nine qualifying performance joins. [Signed 8 KiB review](../../results/experiments/post-x5/stage-8/receipts/stage8-8k-by-stage6.json)

The 64 KiB run stopped after its incremental DRC cleanup. The final constraint report contains 911 maximum-capacitance violations and a maximum-transition violation count of 1. The diagnostic map occupied 9,313,876.875101 cell-area units and the setup report showed +0.03 ns slack. The electrical failure prevented a final DDC and disqualified the map from area and conditional-time comparisons. [Failed mapping evidence](../../results/experiments/post-x5/stage-8/receipts/X4-d64k-w4-l64-25ns-failure.json)

The 32 KiB run stopped before submission. Fresh course-host checks found that the account had lost its ee6455 group and read access to the prescribed SAED32 RVT library. The CAD tool and work directory were accessible. The site administrator must restore the course group and library entitlement before this row can run. [Access evidence](../../results/experiments/post-x5/stage-8/receipts/32k-access-a01.json)

The 8 KiB result contains 948,201 cells including intrinsic constants, with 701 matched SDC commands and zero electrical/timing violations. The reloaded critical path runs from `dut/ieu/c/BaseRdWReg/q_reg[0]` to `dut/priv.priv/csr/counters/HPMCOUNTER_REGW_reg[24][63]` and arrives at 24.344635 ns.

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

The current table contains 16 distinct zero-delay software/hardware pairings, including 9 with qualified area. The reference is original 2×4 X5 at 16 KiB and 239,303,116 cycles. Each joined run matches the synthesizable hardware by its configuration and source identity.

| Policy on the qualified frontier | D-cache | Inference cycles | Mapped area | Throughput/area vs original X5 |
|---|---:|---:|---:|---:|
| mixed | 8 KiB | 234,848,632 | 3,543,568.242297 | 1.256843× |
| scheduled mixed | 16 KiB | 206,417,543 | 4,370,805.708606 | 1.159316× |

The highest measured throughput per area is **mixed at 8 KiB**. The fewest cycles among costed configurations are **scheduled mixed at 16 KiB**. Retain the default 16 KiB hardware and use the layer schedule as the opt-in choice for inference latency. The 8 KiB frozen mixed design is the opt-in choice when throughput per mapped area takes priority.

With original 2×4 software on both geometries, the break-even 64/16 KiB area ratio is 1.050221. Against frozen 16 KiB mixed, original 64 KiB has a 1.001431× break-even area ratio. The latter comparison changes both capacity and software.

The 8 KiB mixed design saves 18.9264% of default X4 whole-core area. At 16 KiB, the independently repeated layer schedule takes 206,417,543 cycles, 9.5397% fewer than frozen mixed on the same hardware.

The scheduled 64 KiB zero-delay result is 198,024,445 cycles and 165,948,342 retirements, matched by the independent repeat. The same verified ELF is 1.042384× faster at 64 than at 16 KiB. At a fixed 64 KiB, scheduling gives 1.109978× over frozen mixed. The same-ELF speedup also sets the break-even 64/16 area ratio. [Bridge identity and repeat](../../results/experiments/post-x5/stage-8/receipts/scheduled-64k-bridge.json)

For the 64 KiB scheduled candidate to match the 8 KiB frozen mixed policy in throughput per area, its mapped area would have to be 4,202,522.34 units, or 1.185958× the 8 KiB area. This is an equality threshold calculated from the two measured cycle counts. [Matched cost thresholds](../../results/experiments/post-x5/stage-8/area_break_even.csv)

The [performance table](../../results/experiments/post-x5/stage-8/performance_area.csv) contains raw receipt hashes, B1/B0 and X5 normalizations, and all feasible Pareto rows. Figures show [cycles and area](../../results/experiments/post-x5/stage-8/cycles-vs-area.pdf), [normalized throughput/area](../../results/experiments/post-x5/stage-8/normalized-throughput-area.pdf) and [area composition](../../results/experiments/post-x5/stage-8/matched-area-composition.pdf).

## Clock sensitivity

The 64 KiB primary electrical failure closed the eligibility gate for all six optional clock points. No tighter clock was submitted.

For B0 at 16 KiB, the tightest verified target so far is 25 ns. The final DDC setup slack is +0.0000686646 ns.

For X4 at 16 KiB, the tightest verified target so far is 25 ns. The final DDC setup slack is +0.510475 ns.

The optional [clock sweep](../../results/experiments/post-x5/stage-8/timing_sweep.csv) records predeclared 22.5 and 20 ns points, with available target-specific diagnostics preserved even if qualification fails. The [conditional time table](../../results/experiments/post-x5/stage-8/conditional_timing.csv) multiplies measured cycles by each independently verified period, assuming the external memory preserves its modeled timing in clock cycles. Those times are pre-layout scenarios.
