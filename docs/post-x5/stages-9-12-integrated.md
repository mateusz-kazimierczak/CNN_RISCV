# RV64IMC post-X5 final experiment round

The starting revision was `f9c2838b18057de7ecc3115cc936f947c96136f1`. The reference timed program uses the frozen scheduled mixed policy. The new combined program adds the verified residual-kernel policy and the two pointwise macro blocks. Each comparison uses the same model and 1,000-byte oracle. The production compiler still selects its established defaults.

| Stage | Outcome |
|---|---|
| 9 · Scheduled cache capacity | All eight 8/32 KiB cells and both 8 KiB repeats verified. The 8 KiB area-efficiency lead versus 16 KiB narrowed from 19.7% at zero added wait to 2.6% at 20 cycles per beat. |
| 10 · Residual kernels | The 16 KiB selected policy reproduced **196,841,891 cycles**, down 4.64% from Stage 6. Stem interleaving and packed fully connected delivered the largest gains. |
| 11 · Pointwise locality | Two macro blocks survived replay screening. At 16 KiB they cut read beats by 5.47% and reduced full-inference cycles by 0.38% at zero added wait and 3.31% at 20 waits. |
| 12 · Hardware feasibility | The directed store/load and hint probes passed. The measured results support retaining the pinned core. No hardware candidate met the implementation gate. |
| Combined software | The 16 KiB run repeated at **196,070,224 cycles**. The 8 KiB run passed at **203,002,550 cycles**. The high-wait cells and alternate-input RTL checks are in progress. |

## What the experiments changed

Paired depthwise taps advanced on 14 nodes. The selected depthwise group saved 1.14M cycles in full inference. The two-channel RGB stem saved 2.35M, and packed fully connected saved 6.08M. Both packed depthwise stores reduced interlocks and increased runtime. Spatial blocking reduced read beats by 36.9% in the screened depthwise windows and increased their total cycles by 33.4%. [Residual kernel results](stage-10.md)

Pointwise macro blocks survived for nodes 32 and 36. Nodes 7, 11, 16, 20 and 58 kept their original tile traversal. The cache model agreed with Wally on 6,192,670 traced accesses. Weight traffic dominated the misses in both complete pointwise traces. Next-line predictions offered high idealized coverage at these two nodes. Very few predictions fit a 168-cycle idle RAM interval in the measured zero-wait traces. Depthwise's lower prediction accuracy implied substantial additional traffic. [Macro-block and trace results](stage-11.md)

The existing store/load interlock protects the synchronous cache-data path, including some different-address accesses. An independent instruction removed the interlock in the probes, but most pairs took the same total cycles. The pinned data-prefetch input has no LSU consumer. Enabling Zicbop and issuing a read-prefetch hint left the cold and warm probe counters identical to their NOP controls. The full scheduled pointwise register tiles retain operand reuse across all loaded packed groups. [Wally feasibility study](stage-12.md)

## First combined full inference

At 16 KiB and zero added RAM wait, the combined ELF completed in **196,070,224 cycles**, 10,347,319 fewer than the frozen Stage 6 scheduled control (5.01%). That is 771,667 fewer cycles than Stage 10 alone on the same geometry. The full inference retired 159,899,002 instructions and matched the independent Spike counts in all 64 operator windows. The repeat matched the complete event stream and output. Load-use events fell from 8,672,736 to 5,947,016. Accepted AHB reads fell from 15,697,072 to 14,843,480 beats. [Primary combined receipt](../../results/experiments/post-x5/final-9-12/full-rtl/layer-k16-l0-a01/validation.json)

At 8 KiB and zero added wait, the same ELF delivered 1.19133× the qualified 25 ns throughput per area of the 16 KiB combined point and 1.45401× that of production X5 at 16 KiB. [8 KiB combined receipt](../../results/experiments/post-x5/final-9-12/full-rtl/layer-k8-l0-a01/validation.json)

## Synopsys and qualification

No new Synopsys synthesis was run in this round. The previously qualified 8 and 16 KiB standard-cell configurations have mapped area and reload timing at 25 ns. The 32 KiB geometry still requires a course-network run. The 64 KiB baseline's residual electrical failure remains recorded. A separate queued cohort covers matched tighter clocks and a future SRAM mapping test. The 64 KiB archived diagnostics identify 479 residual capacitance violations inside D-cache data arrays, 78 elsewhere in that cache and one separate return-stack predictor transition violation. [Deferred run list and diagnostic commands](stages-9-12-deferred-synthesis.md)

[Complete cache sweep](stage-9.md) · [Combined reproduction procedure](stages-9-12-reproduction.md)
