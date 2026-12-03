# Stage 10 residual X5 kernels

The complete-operator screen uses the selected Stage 6 pointwise schedule and the existing 16 KiB D-cache. It compares equal guarded oracle inputs and complete outputs on each candidate and validates window retirements independently in Spike. Production code paths require no residual policy.

The best tested stem schedule interleaved two output channels using the same activation patch. Node 1 fell from 10,700,763 to 8,555,459 cycles (20.05%) and load-use events fell from 2,007,040 to 602,112. The packed fully connected path took 1,335,186 cycles in the same replay batch, versus 7,097,259 for scalar (81.19% fewer). It issued 160,000 packed MAC instructions for 1,280,000 products. Offline corrected biases and full tensor comparisons preserve the existing quantization contract.

| Depthwise policy | Seven-window cycles | Store-to-load interlocks |
|---|---:|---:|
| D0 existing | 50,487,378 | 3,959,948 |
| D1 ordered row weights | 51,598,433 | 3,919,760 |
| D2 paired taps | 50,073,517 | 3,919,760 |
| D3w two 32-bit stores | 55,562,318 | 2,725,004 |
| D3d one 64-bit store | 54,496,764 | 2,635,384 |
| D4 channel group over four pixels | 67,366,048 | 3,919,788 |
| D5 paired taps, 64-bit stores and four-pixel blocks | 73,429,628 | 2,680,208 |

The store alternatives passed full native tensor comparison, sanitizers, independent Spike and RTL replay. The 64-bit path reduced store-to-load interlocks by 33.45%, while its extra packing instructions drove cycles up by 7.94%. The paired-tap method helped the tested 5×5 depthwise shapes and regressed the tested 3×3 shapes. The final per-node policy depends on the complete-depthwise replay and full inference results.

Four-pixel blocking reduced AHB read beats from 3,748,976 to 2,365,944, a 36.89% drop. It increased cycles by 33.43%. The combined variant increased cycles further. D2 alone advanced to the full depthwise family.

![Measured depthwise screening tradeoffs](../../results/experiments/post-x5/stage-10/depthwise-screen.png)

The all-depthwise sweep and selected full inference are in progress. [Reproduction](stage-10-reproduction.md)
