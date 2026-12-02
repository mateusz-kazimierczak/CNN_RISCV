# Independent review of Stage 7 directed fixtures

**PASS for the directed cohort.** Reviewer `/root/joint_cache`, selected GPT-6.2 Astra High, reviewed the Stage 7 tree at `531baade29352ec386278351e8c849860752bd6d`. The selected model and effort are recorded by dispatch. Full inference and the integration bridge receive separate reviews when their evidence freezes.

I read the pinned `src/uncore/ram_ahb.sv` acceptance, registered ready and write→read hazard logic, the passive Stage 7 bus probe and the assembly fixture sources. The eviction fixture checks aligned words at offsets 56 and 64 across a line boundary and forces a fifth congruent line into a four-way set. The independent verifier reads the 48 original compressed AHB traces, raw simulation logs, event records and 1,000-byte output files. It imports no Stage 7 validation code.

All 9,984 observed beats (9,696 reads and 288 writes) matched the expected completion distance from address acceptance: one data-phase edge plus the larger of the programmed delay and the original one-edge back-to-back write-to-read hazard. This included every sequential beat of each eight-beat burst. Every write used all eight byte lanes. Readbacks at written addresses reproduced the last observed write data. Every address/direction/data sequence remained identical across the four delays at fixed fixture and geometry. All recorded fixture outputs matched the expected 1,000 bytes and each raw simulator log reached clean success.

For all 36 nonzero-delay fixture runs, the reported invocation RAM wait equaled delay times the invocation's accepted read and write beats. The warm/cold contrast changed one read fill, eight external beats and 10 + 8 × delay cycles. The dependent/independent contrast changed one interlock and one cycle. These checks qualify the programmed scenarios on this AHB RAM model.

Reproduce from the Stage 5 checkout using a frozen Stage 7 working tree or extract its fixtures with `git -C "$stage7" archive 531baad results/experiments/post-x5/stage-7 | tar xf - -C "$snapshot"`. Run `python3 tools/cvw/post_x5/stage5/review_stage7_directed.py "$snapshot"` to regenerate the counts in `trace-audit.json`.

Reviewer attestation: `/root/joint_cache`, 2026-12-02 UTC.
