# Reproduce the final cache matrix

The pinned experiment input is `6c02ea99b0e2d6b1e4b42ddbc3229bf76cf42ce0`. Use a separate worktree for a new attempt and a fresh WSL project directory. The runner reuses the original canonical seed-1 export and the Stage 7 and Stage 9 simulator families. [Pinned software export procedure](stages-9-12-reproduction.md#build-the-combined-policy) · [Stage 9 qualification procedure](stage-9-reproduction.md#build-and-run-on-wsl)

## Collect and verify published evidence

```sh
python3 -m tools.cvw.post_x5.final_round.matrix_collect
python3 -m unittest -v tools.cvw.post_x5.final_round.test_matrix
python3 tools/cvw/post_x5/stage7/test_verify.py
uv run --offline --python 3.12 --with matplotlib==3.10.8 \
    python -m tools.cvw.post_x5.final_round.matrix_plots
(cd results/experiments/post-x5/final-cache-matrix && shasum -a 256 -c SHA256SUMS)
```

The collector rechecks the exact Spike profile, directed fixtures, canonical output, matched scheduled controls, complete counter payloads, area receipt and repeats. It writes deterministic tables and JSON. An independent run can use `--output /path/to/private-evidence` to keep its receipts separate. Feed its output path to plotting with `--source`. [Machine-readable verification](../../results/experiments/post-x5/final-cache-matrix/verification.json)

## Run new attempts on WSL

Identify the original combined export locally. It contains `X5.elf`, `expected-output.bin`, `contract.json`, `capture.json`, `units.txt` and `units.json`. The preparation command checks the ELF digest against the original and binds the runner, export and archived build and fixture files. The working command used the retained export in the preceding integrated worktree.

```sh
exported=../arch_project-stages9-12/build/experiments/post-x5/final/exports/combined
work=build/experiments/post-x5/cache-matrix
stage=tools/cvw/post_x5/stage7
runner=tools/cvw/post_x5/final_round
host=mateu@100.120.151.72
target=/home/mat/code/arch_project-post-x5-final-cache-matrix-reproduction-a01
python3 -m tools.cvw.post_x5.final_round.matrix_prepare "$exported" "$work/accepted.json"
python3 "$stage/remote.py" "$host" "$target/runner" \
  "$stage/full.py" "$stage/build.py" "$runner/matrix_run.py" "$work/accepted.json"
python3 "$stage/remote.py" "$host" "$target/exports/combined" \
  "$exported"/{X5.elf,expected-output.bin,contract.json,capture.json,units.txt,units.json}
```

Use an active foreground connection to keep the WSL guest alive. Supply the three paths when launching from WSL. The accepted run used `/home/mat/code/arch_project-post-x5-final-cache-matrix-20261209-a02`. Each simulator has a private copy of its runtime inputs and overlay. The current WSL resource allocation allows three concurrent full-inference workers.

```sh
project=/home/mat/code/arch_project-post-x5-final-cache-matrix-reproduction-a01
seven=/home/mat/code/arch_project-post-x5-s7-20261202-a01
nine=/home/mat/code/arch_project-post-x5-s9-20261203-a01
cd "$project"
set -o pipefail
python3 -u runner/matrix_run.py "$project" "$seven" "$nine" --workers 3 | tee matrix.log
```

The preflight checks all twelve retained simulator hashes and qualification receipts. The 32 KiB endpoints start first. Their repeats use separate attempt directories after the primary runs. The queue records one PASS line per completed attempt. If an attempt is interrupted, preserve it and use a fresh project for recovery. The checked-in `infrastructure-a01` receipts show the original detached WSL launch stopping when the guest shut down before any nominal result. The foreground recovery used the same input and simulator hashes.

From the Mac, fetch the receipts once the queue completes. During a live run, `--attempt layer-k32-l0-a01 --partial` with a private `--output` can verify a selected completed attempt. The default collector requires the full matrix and all repeats.

```sh
python3 -m tools.cvw.post_x5.final_round.matrix_collect \
  --fetch "$host" "$target" --output "$work/reproduced-evidence"
```

The original simulator executables, pinned Wally source dependencies and the exact combined ELF are external runtime artifacts. The repository includes their fingerprints and the receipts needed to audit the published analysis offline. [Launch input hashes](../../results/experiments/post-x5/final-cache-matrix/launch-inputs.json)
