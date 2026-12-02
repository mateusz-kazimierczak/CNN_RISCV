# Scheduled mixed ELF at 64 KiB

Reviewer `/root/joint_cache` checked the measurement against the Stage 5 and Stage 6 independent cohorts. Both stock 64 KiB attempts completed in **198,024,445 cycles** and retired **165,948,342 instructions**.

The section 9 runner used the same 64 KiB simulator and resolved configuration as Stage 5's stock mixed run, including four D-cache ways, 256 sets, 64-byte lines and zero added RAM latency. Stage 6's accepted layer schedule uses the same tile at every eligible node. I compared its exact ELF hash, exported entry/return map and independent Spike contract to both bridge receipts. The total and 64 unit retirements, per-unit packed arithmetic counts, full custom instruction forms, exclusive cycle partitions and all 1,000 bytes of the canonical oracle passed. The raw simulation logs show clean target and testbench exit. Both event files have SHA-256 `eee6009e7b92ada6d80f127330d0cb9d48fbe4f0c1feb309bd670eda6da8ae71`.

At fixed 64 KiB, scheduling saved 21,778,355 cycles relative to the unscheduled mixed ELF. At fixed scheduled ELF, changing 16 to 64 KiB saved 8,393,098 cycles. The matched 2×2 cycle interaction was −10,112 cycles relative to unscheduled mixed at 16 KiB. These comparisons use stock zero-delay simulation.

Reproduce with `python3 review_zero_bridge.py <stage5-evidence> <stage6-evidence> ../zero-bridge/layer-64-a01 ../zero-bridge/layer-64-repeat-a01` from this review directory. Both stock attempt directories include the raw logs, monitor counters, linked export metadata and coherent output. The separate primary and repeated verification results record their acceptance scope.

Reviewer attestation: `/root/joint_cache`, 2026-12-02 UTC.
