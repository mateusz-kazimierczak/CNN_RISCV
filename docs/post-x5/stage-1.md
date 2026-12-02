# Stage 1 · CV-Wally hardware counter profiling

**Status: PASS.** The B1 and X1–X5 full-model runs and the independent X5 repeat passed all acceptance gates.

Which parts of the EfficientNet-Lite0 invocation account for X5's remaining cycles? The independent Spike capture counted 78,491,584 memory instructions out of 167,729,178 retirements (46.80%). Pointwise and depthwise convolutions accounted for 149,004,672 retirements (88.8%). Those observations motivated measuring cache service, pipeline waits, dependencies and execution-unit cycles directly.

## Controls and measurement

The experiment started at `0d947879305e94d10a9d38e1b6269173d3202de6` on the `codex/post-x5-stage-1` branch. It used the frozen seed-1 input and the preserved linked ELFs. The input SHA-256 was `656c4935ee43649bf2d57b7b82e4394ea1c9a528b6c0c63148b8c787362d976b`. The hash of the canonical 1,000-byte output was `6df1afb3691f347c05e8e671989c0c2121a6a295ec52a38b11c1422db03e070e`.

Wally was pinned to `712ee9719467e9e9987cebd55926ae8e01b08770` and Verilator to `24b2ac24c721fdad89bba75a492e02c6aa63f32e`. The generated builds verify both caches at four ways × 64 sets × 64 bytes, branch prediction enabled, a 64-bit modeled AHB link and 128 MiB modeled RAM starting at `0x80000000` with zero configured extra RAM latency. X4 and X5 use the same synthesizable RTL. Each full-model run begins with the original startup and input setup, so the measured invocation inherits their cache state.

Each invocation includes the M-stage entry commit and excludes the caller's return-site commit, using the existing `InstrValidM & ~StallW & ~FlushW` predicate. All intervening edges count. The new simulation-only monitor samples the same positive clock edges and uses 64-bit accumulators. It writes one compact record per invocation and one per X5 execution unit. Monitor source hashes, selected generated configuration, RTL ownership hashes and compiled simulator identities are in the run receipts. The original overlays, workload contracts and accepted evidence remain archived in their original locations.

The event dictionary records every source, gate, width and definition. Wally uses fixed event inputs indexed by counter number. Writing a nonzero `mhpmevent` enables that counter subject to inhibit. In particular, the pinned cache FSM's signal called `CacheMiss` describes a line being installed in `STATE_WRITE_LINE`, despite the upstream CSR comment describing a miss start. The experiment samples the source pulses directly. It introduces no target instructions or custom CSR programming. [Event dictionary](../../results/experiments/post-x5/stage-1/event_dictionary.json)

A cache access is Wally's consumed service pulse in ACCESS or ADDRESS_SETUP under its stall and flush gates. Instruction accesses include speculative lookups and accesses for split instruction fetches. D-cache events are classified by the qualified read/write request. A write miss allocates a line. The D-cache profiles do not include uncached bypasses or split misaligned data accesses. The writeback count is a bus data-phase acknowledgement classified by the cache bus FSM. AHB beats are accepted address phases on the modeled SoC link. AHB bytes are nominal transfer sizes and can differ from effective byte strobes on narrow writes. These three observations have different timing and meanings. An address beat, final data beat and line install can appear in different windows, and a speculative fetch can be squashed during a refill. Prior and following pipeline activity can also affect a unit's I-cache and branch events.

The cycle partition starts with commit edges. It then groups remaining edges by LSU only, IFU only, simultaneous LSU and IFU wait, other global hold, decode hold, stage flush and residual, in that priority. Raw cache-busy, dependency, predictor and flush observations can overlap across causes and pipeline stages. A dependency injects a bubble at Decode, whose later M-stage no-commit edge may land in the residual bucket. Predictor redirects count accepted E-stage corrections. Branch and control-mispredict retirements use committed M-stage predictor signals. No packed-lane utilization counter is available. The arithmetic retirement rate counts Xqmac8 and Xdwmac8, with Xrequant shown separately. Bank set/get and post-increment operations are independently checked by the existing decoder. Logical model MACs remain 385,187,552.

## Correctness and directed validation

The stage uses `tools/cvw/run.py` and the existing coherent dirty-cache output projection. A result requires a clean target and testbench exit, no unexpected trap, all 1,000 output bytes, exact total and per-opcode Spike counts, and unchanged simulator and workload identities. Both X5 comparisons run on independent test lists with private ELF/memfile copies. The retained Spike capture exporter revalidates the archived paired histogram files, linked build evidence and canonical input/output before exporting X1–X5.

The X4 smoke fixture uses one of every supported custom form. With profiling disabled and enabled, the same ELF and simulator retired 54 instructions in 91 cycles and produced identical output bytes. The tests also exercised the historical wrong-total, wrong-custom, wrong-post-increment, wrong-bank and incomplete-run rejection gates. The cold and repeated-load variants each retired 61 instructions and 13 branches. One additional cold line raised D-cache read fills from 2 to 3 and D-cache wait from 30 to 40 cycles. The dependent version injected one extra load-use interlock and took one additional invocation cycle compared with the identical cold accesses without a dependency. Five dirty stores to addresses 4 KiB apart in the same set produced five additional write allocations and one 64-byte, eight-beat writeback.

The Stage 1 comparison retains historical config and synthesizable file hashes everywhere. X1–X3 use the current full-inference monitor implementation, which has changed since their captures as the project added extension-specific retirement checks. The comparison requires the same exact historical cycles and retirements on each rebuilt checkpoint. X4 and X5 also preserve the unprofiled monitor hash.

## Full-model comparison

Each row reports a fresh, accepted run with the named checkpoint's original hardware and the same event definitions. CPI divides cycles by retired instructions. MPKI counts installed lines per 1,000 retirements. The CSV includes original counts, per-access fill rates and cycle ratios against historical B1.

| Checkpoint | Cycles | Retirements | CPI | D-cache fills | D-cache MPKI | D-cache wait cycles |
|---|---:|---:|---:|---:|---:|---:|
| B1 | 1,679,179,098 | 1,576,585,275 | 1.065073 | 3,197,420 | 2.028 | 33,121,221 |
| X1 | 687,052,832 | 594,975,670 | 1.154758 | 3,203,743 | 5.385 | 33,187,133 |
| X2 | 517,650,202 | 436,158,109 | 1.186841 | 3,158,075 | 7.241 | 32,694,588 |
| X3 | 505,154,402 | 423,520,020 | 1.192752 | 3,163,702 | 7.470 | 32,750,823 |
| X4 | 305,047,330 | 229,114,977 | 1.331416 | 2,971,537 | 12.970 | 30,787,955 |
| X5 | 239,303,116 | 167,729,178 | 1.426723 | 2,964,248 | 17.673 | 30,714,970 |

From X1 to X5, inference cycles fell 65.17%, while D-cache wait fell 7.45%. D-cache wait grew from 4.83% to 12.84% of total cycles as other costs shrank. Load-use interlocks fell from 35,761,309 to 30,378,816. They increased as a fraction of elapsed cycles over the same progression.

Relative to fresh B1, X5 ran 7.017× faster in simulated cycles and used 85.75% fewer cycles. These values are B1 cycles divided by X5 cycles and one minus the inverse ratio. Absolute D-cache fills fell 7.29%, and blocking fell 7.26%, even as D-cache MPKI rose from 2.028 to 17.673. Load-use interlocks increased from 12,849,437 on B1 to 35,761,309 on X1 and settled at 30,378,816 on X5. The later workload issues many more load-use interlocks in aggregate than B1 despite its shorter cycle budget. Over the same B1-to-X5 comparison, absolute IFU wait fell from 43,731,459 to 3,804,029 and conditional branch mispredicts fell from 3,979,586 to 236,185. These observations describe the workload and hardware progression together.

[Full-model counters](../../results/experiments/post-x5/stage-1/full_model_counters.csv) · [Operator counters](../../results/experiments/post-x5/stage-1/operator_counters.csv) · [Run manifest](../../results/experiments/post-x5/stage-1/run_manifest.json)

[Cycles and CPI](../../results/experiments/post-x5/stage-1/cycles-cpi.pdf) · [I-cache and D-cache fills](../../results/experiments/post-x5/stage-1/cache-fills.pdf) · [Cycle partition](../../results/experiments/post-x5/stage-1/cycle-partition.pdf) · [X5 operator shares](../../results/experiments/post-x5/stage-1/x5-operator-shares.pdf) · [Arithmetic retirements](../../results/experiments/post-x5/stage-1/arithmetic-retirements.pdf)

## X5 execution windows

The exact X5 ELF has 64 direct `JAL ra` call sites to the top-level execution units. The driver validates each encoding and target against the ELF's loaded bytes and each symbol and instruction count against the repeated Spike capture. A unit window starts at its committed entry and ends before its committed caller return site. This includes nested calls, shared outlined helper executions, the return instruction and any intervening stall edges. It excludes the caller's call instruction and any fetch or stall edges before the committed entry. Residual invocation overhead is obtained by subtracting the disjoint unit sums from the full invocation for each event. The result describes the original full-model execution order and cache state. An execution unit can contain multiple nodes, in which case its cycles stay with the unit.

## Measured X5 findings

The two X5 runs reproduced exactly **239,303,116 cycles**, **167,729,178 instructions** and **1.426723 CPI**. Both matched all 1,000 output bytes and every independent Spike custom-opcode count. Their complete counter records matched byte for byte. Full-model RTL and Spike also agreed on 62,237,053 loads, 16,254,531 stores and 8,405,661 conditional branches.

| Observation | X5 count | Rate or context |
|---|---:|---|
| D-cache serviced reads and writes | 62,237,053 + 16,254,531 | 46.80% of retirements |
| D-cache installed lines | 2,964,248 | 3.77652% of D-cache services, 17.67282 per 1,000 retirements |
| Read- and write-allocated D-cache lines | 2,851,301 + 112,947 | 4.58136% of reads and 0.69486% of writes |
| I-cache serviced accesses and installed lines | 171,763,098 and 613 | 0.000357% fills per service, 0.003655 per 1,000 retirements |
| D-cache writebacks | 114,386 | 915,088 modeled AHB write beats |
| AHB read and write bytes | 189,751,104 + 7,320,704 | 23,718,888 read and 915,088 write address beats |
| LSU pipeline wait | 30,714,970 cycles | 12.84% of all cycles, 42.91% of no-commit cycles |
| IFU pipeline wait | 3,804,029 cycles | 1.59% of all cycles, including 6,412 cycles with the I-cache busy |
| LSU and IFU wait union | 34,513,219 cycles | 14.42% of all cycles and 48.22% of no-commit cycles |
| Load-use interlock | 30,378,816 | 12.69% of elapsed cycles at the point of bubble insertion |
| Store-to-load interlock | 6,206,066 | 2.59% of elapsed cycles at the point of bubble insertion |
| Conditional branch mispredicts | 236,185 | 2.81% of retired conditional branches |
| Accepted predictor redirects | 236,387 | Matches all committed control mispredicts |
| Packed arithmetic retirements | 43,922,816 Xqmac8 + 3,831,052 Xdwmac8 | 0.19955 packed MAC instructions per cycle |
| Requantization retirements | 7,369,032 | 0.03079 Xrequant instructions per cycle |

Data-cache wait is a material cost at X5, and load dependencies occur on a comparable scale. All observed LSU wait coincided with D-cache busy. I-cache misses explain very little of the cycle budget. The IFU also stalls to fetch 32-bit instructions split across cache lines. The measured IFU wait without simultaneous I-cache busy can include this and other front-end activity. The monitor does not isolate all of it by cause. The committed packed instruction rate describes the mix and throughput of the original invocation. The trace does not measure arithmetic lane activity or isolate a compute-only runtime.

The exact cycle partition is 167,729,178 commit edges, 30,709,190 LSU-only no-commit edges, 3,798,249 IFU-only, 5,780 simultaneous waits, zero other global holds, 2,288,790 decode-hold edges, 242 flush edges and 34,771,687 residual edges. These sum to 239,303,116. The residual can include bubbles created by earlier dependency holds and redirects. Their raw event counts belong to the injection edge and cannot be added to the partition.

There were no uncached IFU or LSU address beats in either X5 run. The 2,964,861 installed I/D lines account for 2,964,861 read transactions of eight beats. The 114,386 dirty writebacks account for the same number of write transactions of eight beats. At eight bytes per beat, the measured link traffic reconciles exactly. Separately, 3,078,634 D-cache data-phase acknowledgements equal its 2,964,248 installed lines plus 114,386 writebacks.

| Operator family | Cycles | Cycle share | Retirements | Instruction share |
|---|---:|---:|---:|---:|
| Pointwise convolution | 147,230,617 | 61.52% | 98,321,810 | 58.62% |
| Depthwise 3×3 | 35,615,321 | 14.88% | 27,477,425 | 16.38% |
| Depthwise 5×5 | 34,545,432 | 14.44% | 23,205,437 | 13.83% |
| Pointwise + depthwise | 217,391,370 | 90.84% | 149,004,672 | 88.84% |

The 64 operator windows sum to 239,302,748 cycles and 167,729,094 instructions. The remaining 368 cycles and 84 instructions belong to the invocation wrapper and boundary gaps. Every operator's retirements match its independently recorded Spike total. Pointwise windows contain 22,239,396 D-cache wait cycles and 22,929,920 load-use interlocks, respectively 72.41% and 75.48% of the X5 totals. The cycle concentration makes pointwise kernels the natural place to look for differences in cache sensitivity and dependency behavior.

## X4 to X5 on identical hardware

The packed stem saved 65,744,214 cycles relative to X4 (21.55%, 1.2747× speedup). CPI rose from 1.331416 to 1.426723 as retirements fell from 229,114,977 to 167,729,178. Installed D-cache lines fell from 2,971,537 to 2,964,248, and D-cache blocking fell from 30,787,955 to 30,714,970 cycles. D-cache MPKI rose from 12.97 to 17.67 as the instruction denominator contracted. The number of serviced D-cache reads fell by 24,870,444, raising the fills per serviced access from 2.87% to 3.78%. The remaining data-cache cost is now a larger fraction of the shorter invocation.

## Recommendation for the next authorized stage

Use the frozen X5 ELF and the Stage 1 default as the anchor for the proposed one-factor D-cache sweep. Capacity points are 4, 8, 16, 32 and 64 KiB at four ways and 64-byte lines. Associativity points are one, two, four and eight ways at 16 KiB and 64-byte lines. Line sizes are 32, 64 and 128 bytes at 16 KiB and four ways. Deduplicate the default across all three series and keep the I-cache fixed. Compare absolute D-cache waits and fills, read and write AHB traffic, full-model cycles and pointwise windows. Use B1 as the contrast at default geometry and one selected contrasting point. The low I-cache fill and wait counts give no reason to prioritize an I-cache capacity sweep. Any recommendation to adopt a new geometry requires measured improvement with the same correctness and identity checks.


## Reproduction

Use the normal pinned WSL setup and the existing export inputs, with the repository's documented compiler and binutils available. Place the contract-bound `B1.elf`, `X1.elf` through `X5.elf` and their `expected-output.bin` copies in the directories already named by the repository's CV-Wally workflow. Use an isolated project directory on WSL, with a clean pinned Wally tree, Verilator source checkout and its installation under `.deps/`.

```sh
python3 tools/cvw/export_custom_inputs.py --configurations X1 X2 X3 X4 X5 \
  --output build/experiments/post-x5/stage-1/spike-audit/inputs \
  --contract build/experiments/post-x5/stage-1/spike-audit/workloads.json

python3 tools/cvw/launch_windows.py --host "$CVW_HOST" --project "$CVW_WSL_PROJECT" \
  --suite post-x5-stage1 --run-label stage1-fresh

python3 -m tools.cvw.post_x5.collect --host "$CVW_HOST" \
  --project "$CVW_WSL_PROJECT_RELATIVE" --label stage1-fresh \
  --output build/experiments/post-x5/stage-1/collected/stage1-fresh

python3 -m tools.cvw.post_x5.report \
  build/experiments/post-x5/stage-1/collected/stage1-fresh
```

The Windows-owned WSL supervisor retains full simulator logs, ELF/memfile copies, integration manifests, output and event records under `build/experiments/post-x5/stage-1/<label>/`. It runs the short fixtures before launching full X5 and dispatches the comparison matrix after both X5 runs pass and agree. Each comparison runs on its original hardware. B0 was optional and omitted. Use a fresh attempt label after a failed run. A comparison-only retry can use `--retry` with a JSON file naming the absolute `reference_attempt` directory and the comparison `checkpoints`. That path waits for and revalidates the two accepted X5 reference records before launching model jobs. The Stage 1 scripts cap local simulator build jobs at four and full runs at three concurrently per supervisor. The WSL run measured about 261 MiB RSS per X5 process before admitting the other jobs, on a host with 24 visible CPUs and approximately 31 GiB of available VM memory.

The collector expects a path relative to the WSL user's home. The plotter requires Matplotlib and accepts multiple collected attempts when a comparison was retried. It revalidates output and counter hashes, completion text, simulator identity, historical cycles, Spike retirements and the per-unit partition before producing tables and figures.

The accepted records came from WSL attempts `stage1-20261202-a05` (B1, X4, X5 and X5 repeat) and `stage1-20261202-a06` (X1, X2 and X3). The earlier attempts stopped at preflight and yielded no full-model data. The X1–X3 retry verified the historical hardware and configuration hashes separately from their older monitor hashes. The aggregate manifest records both attempts, with one accepted receipt per checkpoint and the independent X5 repeat.

The code changes add the Stage 1 testbench include, supervised run and collection tooling, fixture checks, and a plotting script. Optional arguments in the shared runner and smoke fixture enable the profiling path. The existing 22 CV-Wally integration and overlay unit tests passed. Interpretation is limited by the same-edge definition of wait sources, speculative fetches and the unassigned no-commit residual. The indexed receipts preserve the individual terms and classify the unavailable causes explicitly. [Evidence index](../../results/experiments/post-x5/index.json) · [Spike verification](../../results/experiments/post-x5/stage-1/spike_verification.json)
