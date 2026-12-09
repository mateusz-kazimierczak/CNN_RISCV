# RV64IMC post-X5 final experiment round

The starting revision was `f9c2838b18057de7ecc3115cc936f947c96136f1`. The reference timed program uses the frozen scheduled mixed policy. The new combined program adds the verified residual-kernel policy and the two pointwise macro blocks. Each comparison uses the same model and 1,000-byte oracle. The production compiler still selects its established defaults.

| Stage | Outcome |
|---|---|
| 9 · Scheduled cache capacity | All eight 8/32 KiB cells and both 8 KiB repeats verified. The 8 KiB area-efficiency lead versus 16 KiB narrowed from 19.7% at zero added wait to 2.6% at 20 cycles per beat. |
| 10 · Residual kernels | The 16 KiB selected policy reproduced **196,841,891 cycles**, down 4.64% from Stage 6. Stem interleaving and packed fully connected delivered the largest gains. |
| 11 · Pointwise locality | Two macro blocks survived replay screening. At 16 KiB they cut read beats by 5.47% and reduced full-inference cycles by 0.38% at zero added wait and 3.31% at 20 waits. |
| 12 · Hardware feasibility | The directed store/load and hint probes passed. The measured results support retaining the pinned core. No hardware candidate met the implementation gate. |
| Combined software | All four matched capacity and wait cells passed. The 16 KiB zero-wait run repeated at **196,070,224 cycles**. |

## What the experiments changed

Paired depthwise taps advanced on 14 nodes. The selected depthwise group saved 1.14M cycles in full inference. The two-channel RGB stem saved 2.35M, and packed fully connected saved 6.08M. Both packed depthwise stores reduced interlocks and increased runtime. Spatial blocking reduced read beats by 36.9% in the screened depthwise windows and increased their total cycles by 33.4%. [Residual kernel results](stage-10.md)

Pointwise macro blocks survived for nodes 32 and 36. Nodes 7, 11, 16, 20 and 58 kept their original tile traversal. The cache model agreed with Wally on 6,192,670 traced accesses. Weight traffic dominated the misses in both complete pointwise traces. Next-line predictions offered high idealized coverage at these two nodes. Very few predictions fit a 168-cycle idle RAM interval in the measured zero-wait traces. Depthwise's lower prediction accuracy implied substantial additional traffic. [Macro-block and trace results](stage-11.md)

The existing store/load interlock protects the synchronous cache-data path, including some different-address accesses. An independent instruction removed the interlock in the probes, but most pairs took the same total cycles. The pinned data-prefetch input has no LSU consumer. Enabling Zicbop and issuing a read-prefetch hint left the cold and warm probe counters identical to their NOP controls. The full scheduled pointwise register tiles retain operand reuse across all loaded packed groups. [Wally feasibility study](stage-12.md)

## Combined full inference

The table below records the initial 8 and 16 KiB endpoint campaign. In the completed follow-up, 32 KiB had the lowest cycles and 8 KiB had the highest throughput per area at every sampled wait. The 32 KiB endpoints repeated at 192,839,416 cycles and 456,202,223 cycles. [Final 12-cell combined cache matrix](final-cache-matrix.md)

| Added RAM wait per beat | D-cache | Scheduled control cycles | Combined cycles | Cycle reduction | Throughput per area vs 16 KiB at 25 ns |
|---:|---:|---:|---:|---:|---:|
| 0 | 8 KiB | 212,772,128 | 203,002,550 | 4.59% | 1.191327× |
| 0 | 16 KiB | 206,417,543 | 196,070,224 | 5.01% | 1.000000× |
| 20 | 8 KiB | 647,504,363 | 630,195,313 | 2.67% | 1.000867× |
| 20 | 16 KiB | 538,649,708 | 511,364,819 | 5.07% | 1.000000× |

The 16 KiB combined configuration had the lowest latency at both waits among the measured, synthesis-qualified points. At zero added wait it saved 771,667 cycles over Stage 10 alone on the same geometry. It ran 27.53× faster in cycles than historical B0 and 8.56× faster than B1. The three stretch targets remain unmet. [Primary combined receipt](../../results/experiments/post-x5/final-9-12/full-rtl/layer-k16-l0-a01/validation.json)

Load-use events fell from 8,672,736 to 5,947,016. Accepted AHB reads fell from 15,697,072 to 14,843,480 beats and D-cache wait fell from 20,693,771 to 19,636,029 cycles. Store-to-load interlocks rose from 5,490,282 to 5,642,126. The operator table gives separate counts for all 64 windows. [Operator counters](../../results/experiments/post-x5/final-9-12/combined_operator_counters.csv)

Both capacities are on the measured latency–area frontier. At the shared qualified 25 ns clock, 8 KiB uses 3.544 million mapped area units versus 4.371 million for 16 KiB. Its throughput per area is 19.13% higher at zero added wait and 0.087% higher at 20 added waits. The zero-wait 8 KiB point achieves 1.45401× the throughput per area of production X5 at 16 KiB. Only the two wait endpoints were measured for the combined ELF. [Combined cache matrix and area joins](../../results/experiments/post-x5/final-9-12/combined_cache_matrix.csv)

![Combined policy cycles and qualified throughput per area](../../results/experiments/post-x5/final-9-12/combined-cache-area.png)

## Verification

The 16 KiB zero-wait inference retired 159,899,002 instructions. All 64 operator windows matched the independent Spike retirements. The repeat matched the full event stream, custom-instruction counts, accumulator-bank counters and all 1,000 output bytes. Capture and sanitizer builds matched the intermediate tensors for all 64 operators on each of the seven reference-valid inputs. The frozen oracle rejects the zero-point stress case after 62 operators and both builds matched that disposition. The integrated compiler suite passed 257 tests, with seven optional cases skipped. [Software verification receipt](../../results/experiments/post-x5/final-9-12/software/verification.json) · [Compiler regression](../../results/experiments/post-x5/final-9-12/regressions/compiler.json)

Two additional full-model RTL runs at 16 KiB used seeds `42` and `0xDEADBEEF`. Each matched its own 1,000-byte oracle and independent Spike retirements across all 64 operator windows. Each executable has a separate capture identity and two matching Spike PC histograms. [Alternate-input status and hashes](../../results/experiments/post-x5/final-9-12/additional_input_status.json) · [Final evidence checksums](../../results/experiments/post-x5/final-9-12/SHA256SUMS)

## Synopsys and qualification

The course-network follow-up qualified 32 KiB at 25 ns, expanding the scheduled-policy area comparison to 8, 16 and 32 KiB. Five tighter-clock trials failed timing closure and the sixth stopped at a file-size limit. The 64 KiB baseline retains its electrical failure, with 479 residual capacitance violations in D-cache data arrays, 78 elsewhere in that cache and a separate return-stack predictor transition violation. SRAM mapping remains pending. [Follow-up synthesis report](synopsys-follow-up.md) · [64 KiB and SRAM procedures](stages-9-12-deferred-synthesis.md#64-kib-electrical-diagnosis)

[Complete cache sweep](stage-9.md) · [Combined reproduction procedure](stages-9-12-reproduction.md)
