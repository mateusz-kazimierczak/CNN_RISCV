# Stage 10 residual kernel experiments

The reference is the Stage 6 scheduled mixed ELF with a 16 KiB D-cache, a 16 KiB I-cache and zero added RAM wait. The Stage 6 pointwise tile and scheduling maps are imported as fixed inputs. Each candidate only changes the named residual kernels. The ordinary, instrumented and sanitized native differential runs compare against the archived oracle. The zero-point Softmax case retains its expected diagnostic.

## Build and screen candidate kernels

Use the Stage 6 software toolchain and original verified replay simulator. Stage 10's private build directory is `build/experiments/post-x5/stage-10`. Its `soc` reference points to the frozen Stage 6 replay simulator, and `D0` points to that stage's `layer` software build. Its private `.deps` directory needs a local copy of the xPack toolchain and TFLite Micro headers, plus the pinned Spike and simulator dependencies. The build snapshots resolve artifact paths under the current checkout. [Stage 6 environment](stage-6-reproduction.md)

```sh
screen() {
    uv run --offline --python 3.12 --with-requirements tools/compiler/requirements.txt \
        python -m tools.cvw.post_x5.stage10.screen "$@"
}
screen prepare control
screen measure control --attempt rtl-a02
for label in ordered paired store32 store64 spatial4 combined; do
    screen generate "$label"
    screen correctness "$label"
    screen prepare "$label"
    screen measure "$label"
done
```

The control and candidate windows use the same oracle tensors, node sequence and RTL geometry. The initial depthwise windows are nodes 2, 5, 8, 12, 15, 33 and 37. The same batches measure the RGB stem at node 1 and fully connected at node 61. The replay gates compare all output bytes, guarded data, two independent Spike PC histories, exact retired custom counts and RTL window retirements. Replaying the complete operator preserves its production loop and border paths.

`ordered` hoists the row's weights ahead of MAC operations. `paired` schedules two taps at a time. `store32` and `store64` independently change output writes. `spatial4` completes each accumulation before advancing to an adjacent output pixel of the same group. `combined` evaluates paired loads, 64-bit stores and spatial blocks together. The first two candidates additionally exercise the two stem schedule options and a packed fully connected reduction. The latter uses one corrected INT32 bias per output channel and retains the existing quantization parameters.

## Advance and freeze

```sh
python3 -m tools.cvw.post_x5.stage10.select advance
for label in control $(python3 -m tools.cvw.post_x5.stage10.select advance); do
    screen prepare "$label" --all-depthwise
    screen measure "$label" --all-depthwise
done
python3 -m tools.cvw.post_x5.stage10.select select
screen generate selected --policy results/experiments/post-x5/stage-10/selected_residual_policy.json
screen correctness selected
screen profile selected
screen export selected
screen full selected --attempt selected-a01
screen full selected --attempt selected-a02
python3 -m tools.cvw.post_x5.stage10.collect
python3 -m tools.cvw.post_x5.stage10.compare
uv run --offline --python 3.12 --with matplotlib==3.10.8 python -m tools.cvw.post_x5.stage10.plots
```

Only depthwise policies with lower aggregate screening cycles than the control advance. A maximum of two advance to all sixteen depthwise nodes. The policy for each node is chosen by lower complete-operator replay cycles, with ties retaining the reference. The selected policy is frozen before full RTL. Full validation compares the independent Spike and RTL counts, all canonical output bytes, and both repeat event streams. Packed post-increment stores are bound to their linked opcodes and individual retirement counts in Spike. The unmodified RTL monitor compares the aggregate store count.
