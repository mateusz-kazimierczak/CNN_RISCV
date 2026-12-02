# Reproducing the post-X5 combined experiments

Use the integrated Stages 1–4 commit `f189906926d1acc5fccc17016f5647647634f4c3` for the controls. Run the following from the repository root. The baseline verifier checks the four historical evidence inventories before reading the nine control receipts.

```sh
python3 -m tools.cvw.post_x5.integration_5_8.baselines
```

Use the stage-specific procedures to rebuild the [capacity matrix](stage-5-reproduction.md), [software schedules](stage-6-reproduction.md), [RAM timing model and fixtures](stage-7-reproduction.md) and [synthesis inputs](stage-8-reproduction.md). The independent experiments share an immutable workload and hardware reference. Each uses its own writable directories. The CPU, simulator and CAD limits are recorded in [dispatch.json](../../results/experiments/post-x5/integration-5-8/dispatch.json).

## Running the scheduled ELF on the alternative cache

The zero-delay bridge runs on the original Stage 5 simulator. Supply the verified Stage 6 layer export containing the complete ELF, oracle, capture, contract and both unit maps. The software receipt is the Stage 6 layer run at 16 KiB. The geometry receipt is the frozen mixed run at 64 KiB. The runner verifies both identities before allocating a private overlay for the new inference. On our WSL host the following commands were run from the integration job directory with its stage-local copy of the script.

```bash
stage5=/home/mat/code/arch_project-post-x5-s5-joint-a01
exported=/home/mat/code/arch_project-post-x5-s7-bridge-20261202-a01/exports/layer
bridge=(python3 stage-input-a01/zero_bridge.py
  --stage5 "$stage5"
  --geometry-run "$stage5/attempts/mixed-64-a01/runs"
  --export "$exported"
  --software-run stage-input-a01/layer-run.json
  --kib 64
  --elf-sha256 74167b16afd184965b8ef7f1d1797078217f8e87ee57a01dfe250524caf70029)
"${bridge[@]}" --attempt attempts/layer-64-a01
"${bridge[@]}" --attempt attempts/layer-64-repeat-a01 --repeat-of attempts/layer-64-a01
```

Use fresh attempt directories when reproducing the runs. The repeat compares complete event bytes. The source script and reviewed input hashes are in [zero_bridge.py](../../tools/cvw/post_x5/integration_5_8/zero_bridge.py) and the [preflight receipt](../../results/experiments/post-x5/integration-5-8/reviews/geometry-bridge-preflight.json).

## Checking the scheduled latency sweep

Follow the [bridge procedure](../../results/experiments/post-x5/integration-5-8/latency-bridge/REPRODUCTION.md) for the 0/5/10/20 sweep, archived zero anchors and positive-delay repeat. Once all receipts are available locally, validate them with the following command.

```sh
python3 tools/cvw/post_x5/stage7/bridge_results.py check-published results/experiments/post-x5/integration-5-8/latency-bridge
```

## Checking joins and rebuilding figures

```sh
python3 -m tools.cvw.post_x5.integration_5_8.geometry
python3 -m tools.cvw.post_x5.integration_5_8.comparisons
uv run --python 3.12.7 --with matplotlib==3.10.8 python -m tools.cvw.post_x5.integration_5_8.figures
python3 -m tools.cvw.post_x5.integration_5_8.verify
```

The figure exports use Python 3.12.7 and Matplotlib 3.10.8 with the bundled DejaVu Sans font. The final verifier cross-checks the stage inventories, repeat and cost joins. The comparison generator reads the nominated raw receipts, checks canonical outputs, software identities, counter partitions and matched geometry, and recomputes signed differences and speedups. Stage 8 joins use zero-added-latency cycle counts and the qualified area for that exact geometry. [Evidence directory](../../results/experiments/post-x5/integration-5-8/)


## Rechecking the published evidence

Run the following in a clean checkout of the integrated branch. The first command checks the integrated evidence as committed, including the nested latency inventory. The stage collector tests use discovery in each tool's own directory to resolve its sibling imports.

```sh
(cd results/experiments/post-x5/integration-5-8 && shasum -a 256 -c SHA256SUMS)
python3 -m unittest discover -s tools/cvw/post_x5/stage5 -p test_collect.py
python3 -m unittest discover -s tools/cvw/post_x5/stage7 -p test_verify.py
uv run --offline --python 3.12 --with-requirements tools/compiler/requirements.txt --with matplotlib python -m unittest discover -s synth/tests
python3 -m unittest -v tools.cvw.post_x5.stage8.test_reload
```

The archived compiler regression log records the exact environment, 257 passing tests, and the reasons for seven optional fixture-dependent skips. [Compiler receipt](../../results/experiments/post-x5/integration-5-8/regressions/compiler.json)

To resume the sole blocked primary measurement, the course administrator must restore the account's `ee6455` group and read access to the prescribed SAED32 RVT TT library on ws24. Re-run the standard CAD doctor before resuming attempt `a01`. The supervisor reads the existing 8 and 64 KiB job identities. Recheck the published cost joins and Pareto membership after the 32 KiB job reaches a terminal state. [Exact resume command](stage-8-reproduction.md)
