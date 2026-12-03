# Deferred Synopsys runs for Stages 9–12

The frozen comparison is `f9c2838b18057de7ecc3115cc936f947c96136f1`. This queue is for the authorized course network. Every pending row requires the matched Design Compiler setup and a separate final DDC reload. Use the course limits recorded in Stage 8. Start with the standard doctor and require both `PASS_GROUP_ee6455` and `PASS_LIBRARY_READABLE`. [Stage 8 setup and original queue](stage-8-reproduction.md)

## Standard-cell runs

| Order | Target | Period | Action |
|---:|---|---:|---|
| 1 | X4/X5, 32 KiB D-cache | 25 ns | Resume the existing Stage 8 `a01` queue using its verified input set. Qualify timing and electrical checks, reload the checkpoint and join area to the exact 32 KiB RTL geometry. |
| 2 | B0 and selected qualified X4 geometry | 25 ns | Use the archived 25 ns qualified receipts where the manifest, setup and hardware hashes match. Submit only a missing control. |
| 3 | B0 and selected qualified X4 geometry | 22.5 ns | Start a new matched clock cohort. Change only the target clock and derived clock-dependent constraints. |
| 4 | B0 and selected qualified X4 geometry | 20 ns | Run the same matched cohort at the tighter target. Record every failure and checkpoint disposition. |
| 5 | X4/X5, 64 KiB D-cache | 25 ns | Inspect the failed `15-drc` DDC. A cleanup-only trial requires a specific driver/load diagnosis and a versioned recipe. Keep the original failure and label the new result as a separate flow. |

Use the scheduled-cache results to identify the qualified performance and area-efficiency picks. If they differ, include both X4 geometries in rows 2–4. B0 uses the historical 16 KiB D-cache. At every geometry, hold the 16 KiB I-cache, four ways, 64-byte lines, SAED32 RVT TT/1.05 V/25°C library, timing constraints, core boundary and `USE_SRAM=0` treatment fixed. For 8 or 32 KiB, Stage 8 preparation emits a 25 ns configuration only. Create separate copies with a new name and a changed `clock.period_ns` for the new targets, then diff the resolved manifests and SDCs before submitting. Archive the source hashes, cell counts, area, actual slack, electrical violations, library report and reload agreement. Clock targets are pre-layout experiments.

The old queue retains its original gate on optional clocks. Rows 2–4 are a new cohort. A passing clock and exact RTL hardware identity are required for frequency-dependent throughput-per-area. Use `1 / (period × cycles × area)` at each qualified target. Compare common clocks directly, and label comparisons across separately qualified clock targets.

## 64 KiB electrical diagnosis

The archived reports contain 1,141 capacitance violations before cleanup and 911 afterward. D-cache data-array violations fell from 705 to 479. Another 78 violations remained under the D-cache, including one in the tag array. The worst remaining capacitance was 12.544500 fF against an 8 fF limit, shared by 174 nets. The separate transition violation at `RASPredictor/Ptr[0]` persisted through cleanup. The classification follows mapped net hierarchy. Inspect drivers, fanout, sink pin capacitance and cell library limits on the archived DDC to identify causes. Report the same checks after any repair and make any changed settings explicit. [Hashed diagnostic summary](../../results/experiments/post-x5/stage-9/electrical-diagnosis-64k.json)

```sh
python3 -m tools.cvw.post_x5.stage9.cad_diagnostics \
  results/experiments/post-x5/stage-8/receipts/X4-d64k-w4-l64-25ns-failure.json \
  ../arch_project-stage8/synth/results/20261202T155259Z-feef2ff8fdf9
```

## Separate SRAM-macro cohort

1. Confirm the compatible TT DBs, simulation models and LEFs. The existing NDM build script imports LEF and DB and checks the resulting workspace. DC linking also requires the appropriate logical timing views.
2. Begin with matched B0 and X4 at 16 KiB I-cache and 16 KiB D-cache, both at 25 ns. The pinned Wally wrappers have depth-64 branches for 128-bit cache data and 44-bit RV64 tag macros. The four-way 16 KiB geometry has 64 sets. Inspect elaboration and pin widths to verify both I-cache and D-cache actually map. The 8, 32 and 64 KiB D-caches have 32, 128 and 256 sets and require separately validated macro organization or explicit reporting of partial macro coverage.
3. Check active-low enable and write masks, synchronous read behavior, read-during-write semantics, cache fills, masked writes, eviction, dirty writeback and complete inference against the frozen oracle. Verify mapped macro count, legal model linkage, zero unresolved references, macro timing paths and clean electrical closure after reload. Report measured total area including all macros. A recipe using `SAED32_SRAM` alone is insufficient to establish macro instantiation.
4. If Stage 12 qualifies a netlist-affecting extension, synthesize the accepted extension and a same-geometry unmodified X4 at 25 ns under the same array mapping. Add clock points only after both qualify and a measured cycle benefit warrants them. Pure software candidates reuse a geometry-matched checkpoint.
