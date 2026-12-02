# Stage 3 · Full-model D1 depthwise ablation

## Question and controls

How much of the historical X3-to-X4 cycle saving came from moving the depthwise zero-point correction into constants, and how much came from the packed depthwise kernels? The hypothesis was that the border-exact correction helps on existing X3 hardware, with additional savings from the bank-enabled X4 kernels. The original compiler outputs, model, canonical seed-1 input and full-model invocation boundaries were recovered rather than rebuilt. Starting commit was `0d947879305e94d10a9d38e1b6269173d3202de6`, branch `codex/post-x5-stage-3`.

Every point used the original four-way, 64-set L1 I/D caches with 64-byte lines (16 KiB each), branch prediction, 64-bit AHB and a 128 MiB simulation RAM at `0x80000000` with zero configured additional latency. The counter interval includes the M-stage invocation entry commit, all intervening stalls and the callee's returning instruction. It ends immediately before the caller return-site commit. Kernel timing uses linked routine entries and their validated top-level JAL return sites, with nested calls included. Initialization, allocation and output checks lie outside the timed interval.

## Full invocation

| Checkpoint | Hardware | Instructions | Cycles | CPI |
|---|---|---:|---:|---:|
| X3 | X3 | 423,520,020 | 505,154,402 | 1.192752 |
| D1 | X3 | 389,566,544 | 472,773,235 | 1.213588 |
| X4 | X4 | 229,114,977 | 305,047,330 | 1.331416 |

| Comparison | Instructions saved | Instruction reduction | Cycles saved | Cycle reduction | Cycle speedup | Share of X3→X4 cycle saving |
|---|---:|---:|---:|---:|---:|---:|
| X3 → D1 | 33,953,476 | 8.0170% | 32,381,167 | 6.4102% | 1.068492× | 16.1819% |
| D1 → X4 | 160,451,567 | 41.1872% | 167,725,905 | 35.4770% | 1.549836× | 83.8181% |
| X3 → X4 | 194,405,043 | 45.9022% | 200,107,072 | 39.6131% | 1.655987× | 100% |

Each reduction uses its preceding checkpoint as denominator. The product of the two exact cycle ratios is `(505154402 / 472773235) × (472773235 / 305047330) = 505154402 / 305047330`. CPI rises at both steps because instructions fall proportionally faster than cycles. The hardware-enabled step accounted for 83.82% of the measured X3-to-X4 cycle saving.

![Instruction and cycle savings relative to each preceding checkpoint](../../results/experiments/post-x5/stage-3/stepwise-savings.png)

## Where the cycles changed

| Full-model event or operator family | X3 | D1 | X4 |
|---|---:|---:|---:|
| Depthwise family, cycles | 270,412,418 | 237,518,612 | 70,044,745 |
| Depthwise family, retired instructions | 245,087,905 | 211,134,429 | 50,682,862 |
| Pointwise family, cycles | 148,363,822 | 147,859,977 | 147,429,213 |
| Pointwise family, retired instructions | 98,321,810 | 98,321,810 | 98,321,810 |
| Invocation overhead outside the 64 units, cycles | 378 | 369 | 402 |
| I-cache line fills | 514 | 512 | 624 |
| D-cache read line fills | 3,047,552 | 3,072,707 | 2,858,615 |
| D-cache write line fills | 116,150 | 116,736 | 112,922 |
| Pipeline-blocking D-cache wait, cycles | 32,750,823 | 33,013,412 | 30,787,955 |
| Pipeline-blocking I-cache wait, cycles | 5,517 | 5,481 | 6,418 |
| Load-use hazard bubbles | 34,582,869 | 35,436,324 | 32,357,248 |

Depthwise work accounts for every saved retirement at each transition. Its cycle reduction was 32,893,806 for X3→D1 and 167,473,867 for D1→X4. D1's other operators and invocation overhead together consumed 512,639 additional cycles; the corresponding X4 work saved 252,038 cycles. Pointwise instruction counts were identical even as pointwise cycles moved, consistent with code placement, cache state and predictor history changing across complete invocations. The comparison does not isolate those causes. Each event reconciles across the 64 units plus invocation overhead. The cache-wait and hazard rows are separate event counts and can overlap with other stall observations. [All operators and counters](../../results/experiments/post-x5/stage-3/operator_counters.csv) · [Stage 1 counter definitions](../../results/experiments/post-x5/stage-3/event_dictionary.json)

## Software and area

The 64-node kernel plans differ on exactly the 16 depthwise nodes at each step. D1 adds region-specific corrected biases and a region map for clipped filter windows. The remaining 48 node plans match X3. Linked read-only data rises from 4,916,216 to 5,672,536 bytes (+756,320). Text falls from 32,020 to 31,932 bytes. The border and lookup work, changed addresses and cache effects all enter the software-only measurement.

The generated X4 configuration is byte-identical to X3 with one appended definition enabling `ARCH_PROJECT_XDWMAC8_ENABLED`. X4 uses the D1 constant source and header, prepared IR, kernel memory contracts and memory plan byte-for-byte. The 16 depthwise nodes select the accumulator-bank reduction backend and its kernel-specific load/store sequence. X4 text grows to 38,572 bytes while read-only data stays at 5,672,536 bytes. Both configurations retain the same pointwise kernel plan. The D1-to-X4 measurement covers the changed instruction stream and the bank hardware together.

The previously accepted 25 ns matched synthesis gives 4,359,958.334325 library area units for X3 (and therefore D1) and 4,370,805.708606 for X4, a 10,847.374281-unit increase (+0.2488%). Both mapped cores include register-implemented 16 KiB I/D caches through the external AHB boundary. Physical layout and silicon timing are outside this comparison. [Matched synthesis evidence](../../results/synthesis/x4/comparison-x3.json)

## Verification and provenance

The exporter verified the full inventory of each content-addressed capture, build snapshot, linked execution plan, ordinary Spike output, two independently recorded PC histograms and event streams, the seed-1 input, and all output bytes against the frozen oracle. Both D1 PC histograms and both event tables matched byte for byte. D1 capture ID is `7842871e8857a37f817e42cf1f3c24fcdc26ce2e114a07d0c133eedc135bbff7` and its original ELF SHA-256 is `cccf970c048fb6b61653c81dd6d36d4dbe59923c20c4234fd6cd3cfde46f4ec7`. Decoding this ELF gave entry `0x8000723c`, caller return `0x8000798c`, and output `0x80571060`. Its application banner reports X3, the compiled ISA configuration.

The canonical input SHA-256 is `656c4935ee43649bf2d57b7b82e4394ea1c9a528b6c0c63148b8c787362d976b`. The canonical output SHA-256 is `6df1afb3691f347c05e8e671989c0c2121a6a295ec52a38b11c1422db03e070e`. The full-inference monitor aborts on unexpected traps, incorrect retirements or HTIF failure. Collection also checks complete application output text, testbench success and every byte of dumped output.

An original WSL X3 simulator first ran D1 twice. Both RTL receipts reported 472,773,235 cycles, 389,566,544 instructions and passing application, output and custom-class gates. A post-run operator check called a newer API than the frozen Stage 1 copy supplied. The first supervisor therefore marked its jobs failed after RTL passed. A fresh supervisor revalidated the completed D1 receipts, ran X3 and X4 with their own linked unit maps, and passed all four points. Collection compared the six archived D1 files for each trial byte-for-byte between attempts. The two D1 event files, metrics files, custom-count files and outputs match exactly. All 64 unit retirement counts agree with independent Spike for all four jobs. The fresh controls reproduce every historical Stage 1 full-window counter.

The historical simulator executable SHA-256 was `2fc37b85b6f344798ca376ab86e1057c1d15d2bd5ed67aac5664ff6e6bb322db` for all three X3-hardware runs, and `e2524bc240b5af2fa921cfd7233f44b77828b12494e0b7b317d7ec30f84e07c0` for X4. Each prebuilt binary was checked before and after inference against the Stage 1 receipt. The Stage 1 observer distinguishes post-increment loads and stores. A supplemental Verilator 5.046 macOS build adds eleven committed opcode/funct3 counters. Reversing those eleven event declarations reproduces the original observer byte-for-byte. The original hardware, cache and all remaining integration hashes match.

The macOS X3 and D1 diagnostic simulators have the same SHA-256, `83d942d6bc5ebdde9f707bef9116882ea26cbc7b008ec93986f9a89b42067197`. The host rebuild is a second matched series. All 50 original event counts match at the invocation and in each of its 64 operator windows for X3, D1, the D1 repeat, and X4. All 22 custom mnemonic counts agree with the linked Spike histograms. The two diagnostic D1 runs also match byte-for-byte on their extended event files and output. The table above reports the original WSL series. [Supplemental cross-check](../../results/experiments/post-x5/stage-3/mnemonic_crosscheck.json)

D1 and X3 retire 42,317,184 `xqmac8`, 7,369,032 `xrequant`, 1,572,352 `xlbpi`, 10,656,032 `xldpi`, and 1,405,632 `xsbpi` instructions. D1 retires no bank instructions. X4 retires 3,831,052 packed `xdwmac8` operations and 288,316 of each of four bank sets and four bank gets. X4 uses 12,469,852 `xldpi` and 2,313,504 `xsbpi`. Bank setup and reads are counted separately from arithmetic.

## Artifacts and next experiment

The stage-local contract separates the software label from the RTL extension. The new tools export the three original workloads, run the full matrix, independently compare all 64 operator windows, validate the deterministic repeat, aggregate exact counters and draw the stepwise savings figure. The stage changes consist of experiment-only tools, compact receipts, a report and a proposed paper paragraph. The accepted design, compiler defaults, frozen contracts and original historical summaries retain their prior identities.

Stage 4 can use the accepted X5 hardware and original cache geometry as its control when testing pointwise tiles. These D1 results support a corrected historical decomposition without changing the X5 selection. [Reproduction commands](stage-3-reproduction.md) · [Proposed final-report paragraph](stage-3-report-text.md) · [Stage artifacts](../../results/experiments/post-x5/stage-3/)
