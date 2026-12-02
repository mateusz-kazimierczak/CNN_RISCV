# Stage 2 · D-cache design exploration

**Status: PASS.** All ten X5 points, the B1 contrast and the independent repeat passed. Matched candidate synthesis was blocked.

Stage 1 found 30,714,970 D-cache blocking cycles in the 239,303,116-cycle X5 inference. This experiment asks how that cost responds to changes in capacity, associativity and line size. A larger cache or line may prevent some fills, but longer refills and writebacks can offset the change. The measurements also test whether the same capacity change has a different effect before the custom instructions are enabled.

## Controls and matrix

The starting checkout was `0d947879305e94d10a9d38e1b6269173d3202de6`. Stage 2 was isolated on `codex/post-x5-stage-2` and carried forward the Stage 1 measurement files. The X5 executable SHA-256 is `75f2eddf7de3b165b7ab80733f18eafa3b197315622686289ab5ccaa8d16f8d6`. Each X5 inference uses that byte-identical ELF, the frozen seed-1 input and the exact same expected 1,000-byte output. The expected retirements remain 167,729,178, including the same count for each custom opcode form. The model begins from reset and executes its usual startup before the measured invocation. The resulting cache state at entry includes access history from that startup.

The instruction cache stays at 16 KiB, four ways and 64 bytes per line. The selected RV64IMC hardware extensions, pipeline, predictor, AHB width, 128 MiB modeled RAM, zero configured additional RAM latency, clock, testbench and Stage 1 counters are fixed. The configuration proof restores only three D-cache declarations and recomputes the selected Stage 1 header digest. The simulator also records the elaborated cache set, way and line parameters. The source base is clean CV-Wally `712ee9719467e9e9987cebd55926ae8e01b08770` and Verilator `24b2ac24c721fdad89bba75a492e02c6aa63f32e`.

| Sweep | Values | Fixed D-cache dimensions |
|---|---|---|
| Capacity | 4, 8, 16, 32, 64 KiB | Four ways and 64-byte lines |
| Associativity | One, two, four, eight ways | 16 KiB and 64-byte lines |
| Line size | 32, 64, 128 bytes | 16 KiB and four ways |

The 16 KiB, four-way, 64-byte default is shared, giving ten distinct X5 points. Wally elaborates its tree pseudo-LRU for multiple ways and a fixed victim way at one way. A 64-bit AHB carries four, eight or sixteen beats per D-cache line. The sweep holds both nominal capacity and the other chosen geometry fields fixed on the associativity and line-size axes. The generated config records give capacity, bytes per way, physical tag bits, index bits, offset bits and sets for each design.

The B1 contrast uses the verified Stage 1 B1 default and a new 4 KiB, four-way, 64-byte point on the original B1 base core with its own unchanged executable. The small-capacity contrast was selected before seeing the X5 alternatives so that the B1 run could overlap the other comparisons.

## Verification and metrics

Each configuration undergoes a fixture with dirty congruent stores that exceed the selected associativity, a reload after eviction and checked accesses on both sides of the configured line boundary. The fixture also checks the AHB writeback bytes against the selected line size and compares all 1,000 dirty output bytes. The smoke suite exercises the established wrong-count, incomplete execution and applicable wrong-custom-count rejection cases.

The full-model runner binds the ELF, workload contract, prepared source, generated configuration and preflighted simulator by digest. It checks clean application and testbench exit, full output equality, exact independent Spike retirements and all extension form counts. The default X5 point must reproduce the complete Stage 1 invocation and unit counter payload before releasing the other full-model points. The fastest measured X5 geometry is run again in its own attempt directory and its raw event file must match byte for byte.

The measurement interval is the committed M-stage invocation entry inclusive to the committed caller return site exclusive. CPI is simulated cycles divided by instruction retirements. Speedup divides the matching default cycles by candidate cycles. Cycle reduction is one minus candidate cycles divided by default cycles. A D-cache fill is a line installation, and the per-access fill rate divides that count by serviced D-cache accesses. MPKI divides fills by retired instructions and multiplies by 1,000. D-cache blocking uses the measured simultaneous LSU wait and D-cache busy condition. The event dictionary defines the sources and overlap rules. [Stage 1 event dictionary](../../results/experiments/post-x5/stage-1/event_dictionary.json)

The unchanged X5 plan reports 1,505,280 bytes of activation/scratch workspace, 5,724,248 allocated read-only bytes and 1,505,424 allocated BSS bytes. These static inventories describe the software footprint. The CSV includes effective line transfer footprint as installed lines or writebacks multiplied by the configured line bytes. It also reports accepted AHB addresses and nominal bytes. These measurements count repeated transfers. The dynamic set of unique data addresses and their residency is unavailable because these counters have no address trace.

The X5 unit comparisons use the same 64 linked call windows and independently verified retirements as Stage 1. The per-family CSV includes invocation overhead. Some in-flight events can cross unit boundaries. The full measured cycle totals and counter attribution reconcile over all windows and the wrapper. Cache misses are not categorized into compulsory, conflict and capacity classes by this measurement.

## X5 full-model results

All ten points passed the geometry, exact retirement, execution-unit and output checks. They retired 167,729,178 instructions each. The independent 64 KiB repeat reproduced 227,859,751 cycles and an identical full counter record.

| D-cache capacity | Ways | Line bytes | Cycles | CPI | Speedup vs default | D-cache fills | D-cache wait cycles |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 16 KiB | 4 | 64 | 239,303,116 | 1.4267 | 1.0000× | 2,964,248 | 30,714,970 |
| 4 KiB | 4 | 64 | 267,672,306 | 1.5959 | 0.8940× | 5,696,236 | 59,163,349 |
| 8 KiB | 4 | 64 | 246,523,716 | 1.4698 | 0.9707× | 3,676,274 | 37,999,275 |
| 32 KiB | 4 | 64 | 235,697,226 | 1.4052 | 1.0153× | 2,604,288 | 27,108,649 |
| 64 KiB | 4 | 64 | 227,859,751 | 1.3585 | 1.0502× | 1,820,431 | 19,269,560 |
| 16 KiB | 1 | 64 | 257,505,098 | 1.5352 | 0.9293× | 4,639,622 | 48,929,380 |
| 16 KiB | 2 | 64 | 244,561,749 | 1.4581 | 0.9785× | 3,469,384 | 35,979,369 |
| 16 KiB | 8 | 64 | 238,204,571 | 1.4202 | 1.0046× | 2,855,447 | 29,615,880 |
| 16 KiB | 4 | 32 | 244,747,565 | 1.4592 | 0.9778× | 5,824,936 | 36,165,001 |
| 16 KiB | 4 | 128 | 239,759,104 | 1.4294 | 0.9981× | 1,669,268 | 31,168,248 |

[Full counter matrix](../../results/experiments/post-x5/stage-2/cache_sweep.csv) · [Operator families](../../results/experiments/post-x5/stage-2/cache_operator_families.csv) · [Cycle speedup by geometry](../../results/experiments/post-x5/stage-2/cache-speedup.pdf) · [Fill rates and wait cycles](../../results/experiments/post-x5/stage-2/cache-misses-and-wait.pdf) · [Line traffic](../../results/experiments/post-x5/stage-2/cache-traffic.pdf)

At four ways and 64 bytes per line, going from 4 to 64 KiB monotonically reduced measured cycles. Relative to the default, 4 KiB cost 28,369,190 cycles (+11.85%) and 8 KiB cost 7,220,600 (+3.02%). The 32 KiB point saved 3,605,890 cycles (1.51%). The 64 KiB point saved 11,443,365 cycles (4.78%, 1.0502× speedup).

The 64 KiB point reduced D-cache wait by 11,445,410 cycles, close to its total saving. Fills fell from 2,964,248 to 1,820,431. MPKI fell from 17.673 to 10.853, and the fill rate fell from 3.777% to 2.319%. The installed-line transfer volume fell from 189,711,872 to 116,507,584 bytes. I-cache fills stayed at 613 and load-use interlocks stayed at 30,378,816 across all ten points. This ties the cycle difference to the data-cache configuration under the fixed workload.

The pointwise windows saved 5,825,922 cycles at 64 KiB and the 5×5 depthwise windows saved 4,842,159. Together they account for 93.23% of the total saving. The 3×3 depthwise windows saved another 764,864 cycles. The measured capacity response varies by operator family. The observed aggregate fits either stronger line retention or fewer mapping collisions. The counters do not distinguish those mechanisms.

## Associativity and line-size effects

At 16 KiB/64 B, direct mapping took 257,505,098 cycles, a 7.61% increase relative to the default. It recorded 4,639,622 fills and 278,267 writebacks, compared with 2,964,248 and 114,386 at four ways. Two ways took 244,561,749 cycles. Eight ways reduced cycles to 238,204,571, a gain of 0.46% relative to the default. Ways and sets move in opposite directions when capacity and line size are fixed. The results show placement sensitivity without identifying the miss class for each fill.

At 16 KiB/four ways, 32-byte lines produced 5,824,936 fills versus 2,964,248 at 64 bytes. They transferred slightly fewer fill bytes, 186,397,952 versus 189,711,872, while D-cache blocking grew by 5,450,031 cycles. The 128-byte point reduced fills to 1,669,268 but raised fill bytes to 213,666,304 and writeback bytes to 8,278,528. Its D-cache wait reached 31,168,248 cycles and total cycles increased by 455,988 (0.19%). The 64-byte point was fastest on this axis. Short lines increase transaction frequency, while long lines transfer more data on a miss. Line size also changes the set count, so the traffic and wait measurements do not isolate spatial locality alone.

## B1 capacity contrast

| B1 D-cache capacity | Cycles | Retirements | D-cache fills | D-cache wait cycles |
|---:|---:|---:|---:|---:|
| 16 KiB, verified Stage 1 default | 1,679,179,098 | 1,576,585,275 | 3,197,420 | 33,121,221 |
| 4 KiB, fresh Stage 2 measurement | 1,823,876,523 | 1,576,585,275 | 17,080,530 | 177,995,844 |

Reducing capacity from 16 to 4 KiB added 144,697,425 cycles on B1 (8.62% of the B1 default) and 28,369,190 on X5 (11.85% of the X5 default). The measured capacity change exposes a larger fraction of X5's cycle budget. B1 incurs the larger absolute cost and installs over five times as many lines at 4 KiB as at its default. These results compare the same capacity change on each checkpoint's original hardware. [B1 contrast counters](../../results/experiments/post-x5/stage-2/cache_b1_contrast.csv)

## Area, timing and configuration choice

The CAD host responded and reported Synopsys Design Compiler X-2025.06. Two access probes both failed the `ee6455` group and matched SAED32 library readability checks. The new 64 KiB and 8 KiB synthesis contrasts are blocked. Their mapped area and timing are unavailable. The historical accepted X4/X5 default has an exact matching config hash, 4,370,805.708606 library area units, and +0.510475 ns setup slack at the 25 ns synthesis target. Its cache arrays use standard-cell mapping. [Synthesis status](../../results/experiments/post-x5/stage-2/cache_synthesis.csv)

The 64 KiB/four-way/64 B point is the fastest tested X5 geometry and uses four times the default data capacity. The 32 KiB point is a capacity compromise with a 1.51% cycle reduction. At the original 16 KiB capacity, eight ways reduced cycles by 0.46%. Across the measured points, the capacity-and-cycle frontier comprises 4 KiB/four ways, 8 KiB/four ways, 16 KiB/eight ways, 32 KiB/four ways and 64 KiB/four ways, all at 64 bytes per line. Capacity is the configured data capacity. Candidate area, clock frequency and area-normalized speedup require a matched implementation. The measured 39,812,555-cycle span between the 4 and 64 KiB points establishes workload sensitivity for the cache exploration criterion.

## Reproduction

Work from a separate WSL project with the pinned dependencies, frozen X5 and B1 inputs, and the Stage 1 accepted receipts. The run supervisor caps concurrent full simulations at eight and concurrent simulator builds at two, with up to four build jobs each. Stage 1 profiled binaries used approximately 261 MiB RSS per process on this host. WSL reported 24 visible CPUs and approximately 31 GiB available before the sweep. The supervisor keeps a separate result directory per geometry and writes completion receipts and logs. The repeat has its own attempt directory. Large executables and compiled simulators remain on WSL.

```sh
python3 tools/cvw/launch_windows.py --host "$CVW_HOST" --project "$CVW_WSL_PROJECT" \
  --suite post-x5-stage2 --run-label stage2-fresh

python3 -m tools.cvw.post_x5.collect --stage 2 --host "$CVW_HOST" \
  --project "$CVW_WSL_PROJECT_RELATIVE" --label stage2-fresh \
  --output build/experiments/post-x5/stage-2/stage2-fresh

python3 -m tools.cvw.post_x5.collect --stage 2 --host "$CVW_HOST" \
  --project "$CVW_WSL_PROJECT_RELATIVE" --label stage2-fresh-repeat \
  --output build/experiments/post-x5/stage-2/stage2-fresh-repeat

python3 -m tools.cvw.post_x5.report2 build/experiments/post-x5/stage-2/stage2-fresh \
  --repeat build/experiments/post-x5/stage-2/stage2-fresh-repeat
```

The verified runs are in WSL attempt `stage2-20261202-a01`. The winner repeat is in `stage2-20261202-a01-repeat`. Revalidation checked the complete 1,000-byte outputs, workload and simulator hashes, exact retirements, every X5 custom count, the 64 execution-unit totals and the default configuration's complete Stage 1 event record. The 22 existing CV-Wally integration and overlay unit tests passed. Stage 2 adds opt-in overlay generation, cache-directed fixtures, the sweep supervisor, collection and reporting. The Stage 1 evidence checksums and accepted project configurations remain intact. [Evidence index](../../results/experiments/post-x5/stage-2/index.json) · [Default versus winner](../../results/experiments/post-x5/stage-2/winner_comparison.json)

If Stage 3 is authorized, use the original 16 KiB/four-way/64 B geometry for the X3/D1/X4 ablation. That preserves the historical comparison.
