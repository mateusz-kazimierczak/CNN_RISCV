# Deferred Synopsys runs for Stages 9–12

The frozen comparison is `f9c2838b18057de7ecc3115cc936f947c96136f1`. This queue is for the authorized course network. Every pending row requires the matched Design Compiler setup and a separate final DDC reload. Use the course limits recorded in Stage 8. Start with the standard doctor and require both `PASS_GROUP_ee6455` and `PASS_LIBRARY_READABLE`. [Stage 8 setup and original queue](stage-8-reproduction.md)

## Standard-cell runs

| Order | Target | Period | Action |
|---:|---|---:|---|
| 1 | X4/X5, 32 KiB D-cache | 25 ns | Resume the existing Stage 8 `a01` queue using its verified input set. Qualify timing and electrical checks, reload the checkpoint and join area to the exact 32 KiB RTL geometry. |
| 2 | B0 16 KiB, X4 8 KiB, X4 16 KiB | 25 ns | Reuse the three archived matches. Verify the manifest, setup and hardware hashes. |
| 3 | B0 16 KiB, X4 8 KiB, X4 16 KiB | 22.5 ns | Submit three jobs as a new matched clock cohort. Change only the target clock and derived clock-dependent constraints. |
| 4 | B0 16 KiB, X4 8 KiB, X4 16 KiB | 20 ns | Submit three jobs in the same matched cohort at the tighter target. Record every failure and checkpoint disposition. |
| 5 | X4/X5, 64 KiB D-cache | 25 ns | Inspect the failed `15-drc` DDC. A cleanup-only trial requires a specific driver/load diagnosis and a versioned recipe. Keep the original failure and label the new result as a separate flow. |

Use X4 16 KiB for the measured cycle winner and X4 8 KiB for the measured zero-wait area-efficiency winner. B0 uses the historical 16 KiB D-cache. At every geometry, hold the 16 KiB I-cache, four ways, 64-byte lines, SAED32 RVT TT/1.05 V/25°C library, timing constraints, core boundary and `USE_SRAM=0` treatment fixed. For 8 or 32 KiB, Stage 8 preparation emits a 25 ns configuration only. Create separate copies with a new name and a changed `clock.period_ns` for the new targets, then diff the resolved manifests and SDCs before submitting. Archive the source hashes, cell counts, area, actual slack, electrical violations, library report and reload agreement. Clock targets are pre-layout experiments.

The old queue retains its original gate on optional clocks. Rows 2–4 are a new cohort. A passing clock and exact RTL hardware identity are required for frequency-dependent throughput-per-area. Use `1 / (period × cycles × area)` at each qualified target. Compare common clocks directly, and label comparisons across separately qualified clock targets.

## Active course run

On December 4, 2026, the course preflight verified `ee6455` membership, the SAED32 RVT library and Design Compiler X-2025.06. The resumed 32 KiB run is `20261204T133323Z-eefc9a635074`. The three archived 25 ns controls were rechecked against their geometry hashes, library reports, mapped area, SDC and final checkpoint hashes.

### Workstation handoff

The six clock jobs were staged and the queue was transferred to `ws24` with course approval for unattended execution. It runs under `nohup` in `$HOME/synthesis_jobs/final-9-12-ws24-a01`. `jobs.tsv` lists the ordered job IDs and `progress.log` records transitions. The runner waits for the existing 32 KiB worker and uses the same account lock for each synthesis and independent checkpoint reload. It stops at an ambiguous worker or stale lock so a resumed queue cannot duplicate a live job. The original 32 KiB worker was started over foreground SSH and was still live at handoff. The new clock trials are workstation-launched.

```sh
ssh nthu-ee-ws24 'cat ~/synthesis_jobs/final-9-12-ws24-a01/jobs.tsv ~/synthesis_jobs/final-9-12-ws24-a01/progress.log'
```

The Mac clock supervisor and the old 32 KiB monitor were retired during the handoff. Use the workstation queue's job IDs for status and fetch from the integrated worktree, or the Stage 8 worktree for the original 32 KiB trial.

### Foreground reproduction

The new clock supervisor uses immutable copies of the Stage 8 input tree, the 25 ns configurations and the fetched smoke receipt. It checks all three geometries at both tighter targets before taking the queue lock. Each generated package differs from its 25 ns control only in the clock period. The supervisor waits for the primary trial and its reload to reach a verified terminal state. Each clock trial uses one core and the shared course-account lock. A successful trial receives a separate DDC reload and a check of the serialized clock and all other SDC commands.

```sh
stage8=../arch_project-stage8
base=build/experiments/post-x5/stage-8
smoke=20261202T131204Z-1727d84c2017
mkdir -p "$base/configs" synth/results
cp -p -n "$stage8/synth/configs/nthu.local.json" synth/configs/nthu.local.json
cp -Rp -n "$stage8/synth/results/$smoke" synth/results/
cp -Rp -n "$stage8/$base/inputs" "$base/"
cp -p -n "$stage8/$base/configs/"*25ns.json "$base/configs/"

/usr/bin/caffeinate -i python3 -u -m tools.cvw.post_x5.final_round.synthesis \
  --attempt build/experiments/post-x5/final/synthesis-a01 \
  --after-stage8 "$stage8/$base/a01" --archive ../arch_project --smoke-job "$smoke"
```

Use `--prepare-only` to verify the inputs without claiming the queue. The ordered jobs and predecessor are recorded in `synthesis-a01/plan.json`. The first new job ID appears in `synthesis-a01/queue.json` after the 32 KiB trial clears the lock. The supervisor runs from the Mac and uses foreground SSH. If interrupted, resume with the same `--attempt` so it checks recorded job IDs before submitting anything new.

## 64 KiB electrical diagnosis

The archived reports contain 1,141 capacitance violations before cleanup and 911 afterward. D-cache data-array violations fell from 705 to 479. Another 78 violations remained under the D-cache, including one in the tag array. The worst remaining capacitance was 12.544500 fF against an 8 fF limit, shared by 174 nets. The separate transition violation at `RASPredictor/Ptr[0]` persisted through cleanup. The classification follows mapped net hierarchy. Inspect drivers, fanout, sink pin capacitance and cell library limits on the archived DDC to identify causes. Report the same checks after any repair and make any changed settings explicit. [Hashed diagnostic summary](../../results/experiments/post-x5/stage-9/electrical-diagnosis-64k.json)

```sh
python3 -m tools.cvw.post_x5.stage9.cad_diagnostics \
  results/experiments/post-x5/stage-8/receipts/X4-d64k-w4-l64-25ns-failure.json \
  ../arch_project-stage8/synth/results/20261202T155259Z-feef2ff8fdf9
```

## Separate SRAM-macro cohort

The December 4 read-only probe verified the SRAM TT DB and LEF and found `verilog/saed32sram.v`. The LEF exposes `SRAM1RW64x128` for data and lacks an exact depth-64, 44-bit tag cell. A full macro trial still requires a validated tag composition and compatible write-mask and read timing. The probe did not establish simulation or mapping qualification.

1. Confirm the compatible TT DBs, simulation models and LEFs. The existing NDM build script imports LEF and DB and checks the resulting workspace. DC linking also requires the appropriate logical timing views.
2. Begin with matched B0 and X4 at 16 KiB I-cache and 16 KiB D-cache, both at 25 ns. The pinned Wally wrappers have depth-64 branches for 128-bit cache data and 44-bit RV64 tag macros. The four-way 16 KiB geometry has 64 sets. Inspect elaboration and pin widths to verify both I-cache and D-cache actually map. The 8, 32 and 64 KiB D-caches have 32, 128 and 256 sets and require separately validated macro organization or explicit reporting of partial macro coverage.
3. Check active-low enable and write masks, synchronous read behavior, read-during-write semantics, cache fills, masked writes, eviction, dirty writeback and complete inference against the frozen oracle. Verify mapped macro count, legal model linkage, zero unresolved references, macro timing paths and clean electrical closure after reload. Report measured total area including all macros. A recipe using `SAED32_SRAM` alone is insufficient to establish macro instantiation.
4. Stage 12 retained the pinned core. Both combined software configurations use the exact existing X4 hardware at their respective cache geometry.
