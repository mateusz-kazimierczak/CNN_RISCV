# Stage 9 evidence schema

`scheduled_cache_matrix.csv` has one nominal row for each scheduled D-cache capacity and model RAM wait. The four capacities are 8, 16, 32 and 64 KiB. The four wait values are 0, 5, 10 and 20 additional cycles per accepted RAM beat. The exact same linked scheduled executable is used for all rows.

| Column | Meaning |
|---|---|
| `dcache_kib`, `added_wait_cycles` | D-cache capacity and modeled RAM wait. The I-cache is 16 KiB, both caches are four-way and the line size is 64 bytes. |
| `cycles`, `instructions` | Full inference counters from committed invocation entry through the edge before the caller return-site commit. |
| `events_sha256`, `source` | Full raw event digest and verification record or previously verified bridge table. |
| `frozen_mixed_cycles_same_hardware_and_wait`, `cycles_saved_vs_frozen_mixed` | Matched software comparison. A blank indicates that frozen mixed was unmeasured at that geometry and delay. |
| `ahb_read_beats`, `ahb_write_beats`, `d_cache_wait` | Accepted AHB transfer beats and D-cache blocking cycles. Stall counters can overlap. |
| `matched_25ns_synthesis_status`, `qualified_area` | Stage 8 outcome and DC mapped-core cell area in the exact synthesizable cache geometry. |
| `inferences_per_second_per_area_25ns` | `40,000,000 / (cycles × qualified_area)`, conditional on running the mapped core at the 25 ns target. |
| `throughput_per_area_vs_scheduled_16k` | Ratio to the scheduled 16 KiB control at the same modeled wait and common 25 ns target. |
| `8k_break_even_cycles_at_equal_clock` | For each 8 KiB row, the scheduled 16 KiB cycle count at the same delay multiplied by the 16-to-8 ratio of the qualified areas. |

Area-derived cells are blank when electrical or timing qualification is unavailable. Qualification at 25 ns is pre-layout. Physical frequency and power are unmeasured.

`hardware/` and `fixtures/` contain the separately verified build manifests and directed AHB transfer receipts. Each of the eight new hardware/latency combinations has four fixtures. `receipts/` retains raw complete inference counters, linked operator maps and the 1,000-byte oracle comparison for every new nominal and repeated run. Repeat attempts carry the suffix `a02`.
