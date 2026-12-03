# Stage 9 scheduled cache sweep reproduction

The source reference is `f9c2838b18057de7ecc3115cc936f947c96136f1`. Stage 9 extends the verified scheduled mixed ELF across 8 and 32 KiB D-caches at 0, 5, 10 and 20 extra RAM wait cycles per beat. The 16 and 64 KiB rows come from the independently verified Stages 5–8 latency bridge. The scheduled program, input, oracle, four ways, 64-byte lines and 16 KiB I-cache are common. [Original scheduled latency bridge](../../results/experiments/post-x5/integration-5-8/latency-bridge/REPRODUCTION.md)

## Build and run on WSL

Use the pinned Stage 7 environment and its original immutable references. The Stage 9 runner uses the 8 and 32 KiB historical Stage 2 overlays as the zero-delay sources, then applies the same Stage 7 RAM handshake instrumentation. Each geometry and delay has a private build and four directed AHB checks. Use separate attempt names and writable paths for a new run. [Stage 7 environment](stage-7-reproduction.md)

Export the publicly identified Stage 6 scheduled executable using the [bridge export procedure](../../results/experiments/post-x5/integration-5-8/latency-bridge/REPRODUCTION.md). The exported ELF SHA-256 must be `74167b16afd184965b8ef7f1d1797078217f8e87ee57a01dfe250524caf70029`. The independently checked Spike capture is `b3d51862d158fbe4a4236f6d45c53a84b765e13bc226c6af3c77f699c3fdfe48`.

Place the Stage 7 `build.py`, `fixtures.py`, `full.py` and `ram_bus.svh` beside Stage 9's `measure.py` in the private WSL `runner` directory. Use `remote.py` from the Stage 7 reproduction workflow to upload these files. Verify the uploaded hashes with `sha256sum`. The private project needs read-only links to the same pinned `cvw`, `verilator` and `verilator-src` dependencies as the Stage 7 project. The original launch used the following paths.

```bash
project=/home/mat/code/arch_project-post-x5-s9-20261203-a01
exported=/home/mat/code/arch_project-post-x5-s7-bridge-20261202-a01/exports/layer
historical=/home/mat/code/arch_project-post-x5-s7-20261202-a01
cd "$project"
python3 -u runner/measure.py "$project" "$exported" "$historical" --workers 3
```

The two scheduled 8 KiB repeats use independent attempt directories. A passing repeat must match complete event bytes, both custom-instruction counter files and all 1,000 output bytes. For all new runs, local verification checks the geometry, fixtures, executable and independent 64-window Spike counts against the RTL output.

## Collect and regenerate

After the queue reaches a successful terminal state, run the following from the Stage 9 worktree.

```sh
host=mateu@100.120.151.72
project=/home/mat/code/arch_project-post-x5-s9-20261203-a01
python3 -m tools.cvw.post_x5.stage9.publish --fetch "$host" "$project"
uv run --offline --python 3.12 --with matplotlib==3.10.8 python -m tools.cvw.post_x5.stage9.plots
```

The publisher can recheck existing evidence without `--fetch`. The qualified area join uses only exact-geometry 25 ns results. The common clock cancels in the relative efficiency ratio. Results retain the measured RTL cycles when a cost is pending or the checkpoint failed electrical closure.
