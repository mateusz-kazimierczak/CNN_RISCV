# Independent Stage 7 review

**PASS.** Reviewer `/root/joint_cache` verified the 16 nominal full-model measurements and the mixed 16 KiB, 20-cycle repeat from frozen commit `5e59d0a3765096bc3c092d72fffe4f9c37ed02a8`. The repeat reproduced the complete event file at 560,436,382 cycles. The prior directed review covered all 48 fixtures and decoded 9,984 AHB beats, including 288 writes.

The reviewer used a separate parser for raw RTL events, retirements, target output, passive-observer log entries, fixture hardware and independent software identities. It checked all 1,024 published operator windows, 20 matched comparisons and 12 finite-difference slopes. B1's new 64 operator windows matched its Spike capture. Its zero-delay invocation matched the historical complete total counter record, which predates that operator instrumentation. The original and mixed X5 zero-delay files matched the historical stock files byte for byte, including the separate Stage 5 64 KiB mixed run.

At 20 extra wait edges per accepted beat, original X5 took 731,868,518 cycles. The mixed ELF took 560,436,382 cycles at 16 KiB and 417,269,169 cycles at 64 KiB. The same-ELF capacity saving rose from 8,382,986 cycles at zero delay to 143,167,213 cycles at 20. The measured fills, writebacks, bus beats and interlock counts were constant across all four waits within each fixed cohort. At every positive delay, the observer’s invocation RAM wait equaled that delay multiplied by the accepted read and write beats. The Stage 7 report distinguishes this measurement from overlapping core wait and hazard signals.

Reproduce from this directory with `python3 review_stage7_full.py <stage7-checkout> <stage5-results-directory>`. The machine-readable review records the source commit, hashes of the exact verifier and reviewed files, cycle matrix and repeated event digest.

Reviewer attestation: `/root/joint_cache`, 2026-12-02 UTC.
