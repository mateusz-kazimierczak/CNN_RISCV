# AI use in the post-X5 experiments

Four GPT-6.2 Astra specialists ran with the explicit high reasoning-effort setting. Each launch returned its own agent ID. The selection was confirmed by the dispatch API. A separate backend model identifier was unavailable. The user approved starting the fourth agent after a slot opened because the orchestrator counted toward the four-active-agent limit. The Stage 5 WSL matrix kept running while the fourth agent began Stage 6 on the Mac. [Dispatch and host limits](results/experiments/post-x5/integration-5-8/dispatch.json)

| Stage | Agent ID | Work and independent review |
|---|---|---|
| 5 | `/root/joint_cache` | Implemented the capacity-by-tiling matrix and verified the fixed ELFs, geometry and repeats. Independently checked Stage 7 bus traces and the full latency matrix, plus the scheduled zero-delay and latency bridges. |
| 6 | `/root/load_schedule` | Implemented opt-in instruction schedules, screened complete operators, froze the layer policy and verified the winning ELF twice. Independently checked CAD controls, matched hierarchy partitions and hardware/software joins. |
| 7 | `/root/memory_latency` | Qualified the RAM latency model, directed handshake tests, reference cohorts and scheduled bridge. Independently recomputed the Stage 5 matrix, interaction and near-tie repeat selection. |
| 8 | `/root/matched_synthesis` | Qualified CAD and geometry-specific input packages, reloads, cost breakdowns and Pareto joins. Independently decoded Stage 6 Spike captures against the linked executable and checked the scheduling repeat and export. |

Each specialist used a separate Git worktree rooted at `f189906926d1acc5fccc17016f5647647634f4c3`. The orchestrator allocated process slots, verified historical inventories, ran the stock scheduled 64 KiB bridge, recomputed comparisons from raw events, assembled the report and ran the combined regressions. Simulation and synthesis processes used their own host job directories. The final integrated measurements are linked from the [consolidated report](docs/post-x5/stages-5-8-integrated.md).


| Stage | Start status | Independent result | Cross-review |
|---|---|---|---|
| 5 | Dispatched at frozen Stage 4 revision | PASS | The Stage 7 specialist verified the cache matrix and repeats. |
| 6 | Dispatched at frozen Stage 4 revision | PASS | The Stage 8 specialist verified the replay screen, full runs and selected export. |
| 7 | Dispatched at frozen Stage 4 revision | PASS | The Stage 5 specialist verified the fixtures, full sweep and positive-delay repeat. |
| 8 | Dispatched at frozen Stage 4 revision | PARTIAL | The Stage 6 specialist verified the 8 KiB reload, 64 KiB electrical failure, 32 KiB access blocker and eligible performance/area rows. |

The [review log](results/experiments/post-x5/integration-5-8/review_log.json) identifies the independent receipts for the stage and combined experiments.
