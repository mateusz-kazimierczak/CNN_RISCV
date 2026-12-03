# Stage 11 pointwise locality experiment

The reference is the frozen Stage 6 scheduled mixed ELF and the same 16 KiB I-cache, four ways and 64-byte lines. The macro block changes loop order outside the original register tile. Every output consumes a full input-channel reduction before requantization. Spatial and output-channel tails retain the checked routines. The working-set estimate reserves 25% of the cache for replacement conflicts, descriptors and other traffic. The estimate prunes the screen and makes no cycle prediction.

## Screen macro blocks

Use the same local toolchain and frozen `soc` simulator as Stage 10. Place a read-only link to the Stage 6 `layer` build as `build/experiments/post-x5/stage-11/control`. Place a read-only link to the same Stage 6 simulator as `build/experiments/post-x5/stage-11/soc`. [Toolchain and archive setup](stage-6-reproduction.md)

```sh
screen() {
    uv run --offline --python 3.12 --with-requirements tools/compiler/requirements.txt \
        python -m tools.cvw.post_x5.stage11.screen "$@"
}
for label in control small roomy; do
    if test "$label" != control; then screen generate "$label"; fi
    screen prepare "$label"
    screen measure "$label"
done
python3 -m tools.cvw.post_x5.stage11.collect
screen generate selected --macros results/experiments/post-x5/stage-11/selection.json
screen profile selected
screen export selected --export build/experiments/post-x5/stage-11/exports/selected
```

The fixture order and simulator stay fixed, including the appended depthwise sentinel. Each generated candidate is compared in native, full-tensor capture, ASan/UBSan, ordinary Spike and two exact profiling Spike replays. Only a macro option that improves its operator's cycle count by more than 1% advances. The policy is frozen before full inference.

## Rerun the Wally trace

Create a private WSL directory with the original Stage 7 dependencies. Copy the Stage 7 `build.py` and `ram_bus.svh` and this stage's `address_trace.svh` and `host_run.py` into `runner/`. Apply `build_trace.patch` to the runner's copy of `build.py`. It adds the passive trace probe to a separately hashed testbench. Use the same scheduled Stage 6 export as the Stage 9 controls.

```sh
cd /home/mat/code/arch_project-post-x5-s11-a03
base=/home/mat/code/arch_project-post-x5-s7-bridge-20261202-a01/exports/layer
python3 runner/host_run.py "$PWD" 16 0
python3 runner/host_run.py "$PWD" 16 0 --export "$base" --attempt layer-16k-trace-a01
gzip -k -n -1 attempts/layer-16k-trace-a01/runs/events.json.trace
```

The probe records the warm tag, valid, dirty and replacement arrays at each operator entry. It logs complete windows for nodes 36, 37 and 58 and limits other nodes to the first 8,192 D-cache accesses. Detailed windows have a hard cap of 20 million accesses. The event count at each window exit reveals clipping. The full event JSON must match the frozen scheduled 16 KiB counter record byte-for-byte.

```sh
work=build/experiments/post-x5/stage-11/traces
host=mateu@100.120.151.72
python3 -m tools.cvw.post_x5.stage11.fetch_trace "$host" /home/mat/code/arch_project-post-x5-s11-a03 "$work"
python3 -m tools.cvw.post_x5.stage11.regions ../arch_project-stage6/build/experiments/post-x5/stage-6/layer "$work/regions.json"
python3 -m tools.cvw.post_x5.stage11.trace_analysis "$work/events.json.trace.gz" "$work/regions.json" "$work/analysis.json"
```

The model checks the predicted hit, miss and way per access against Wally. First-touch and reuse intervals refer to the captured operator window. Shadow caches use bounded fully associative LRU at specified depth thresholds. Idealized victim and prefetch buffers have four entries. Prefetch lead thresholds use eight AHB beats at zero and 20 extra waits, before contention and request overhead. Prediction accuracy and coverage are trace estimates.

## Full inference at both capacities and delays

Prepare a private WSL directory with the Stage 7 `build.py` and `full.py` in `runner/`. Use the already qualified Stage 7 16 KiB and Stage 9 8 KiB geometry/delay families. Transfer the selected export using the WSL upload helper, verify the ELF hash from its contract and run `runner/run-cache-points.sh` from the private project root. It reads the existing qualified projects and writes one isolated attempt for each of 16 KiB and 8 KiB at zero and 20 added wait cycles. After the queue completes, fetch and verify the compact measurement receipts.

```sh
python3 -m tools.cvw.post_x5.stage11.measurements --fetch "$host" /home/mat/code/arch_project-post-x5-s11-candidates-a01
```
