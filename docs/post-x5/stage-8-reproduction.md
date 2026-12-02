# Stage 8 synthesis reproduction

Run from the isolated Stage 8 worktree. The accepted, read-only archive is the sibling `../arch_project`. The current run ID is `a01`. Substitute actual archive and worktree paths when reproducing on another machine. Use the authorized local site JSON, trusted SSH setup and clean pinned Wally checkout as described in `synth/README.md`. The historical job manifests resolve the original frozen files under the archive's `build/cvw/cad`.

## Verify inputs and historical results

```sh
python3 -m unittest discover -s synth/tests -v
python3 -m unittest -v tools.cvw.post_x5.stage8.test_reload
python3 tools/nthu_synth.py doctor
python3 -m tools.cvw.post_x5.stage8.prepare --archive ../arch_project
python3 -m tools.cvw.post_x5.stage8.hierarchy --archive ../arch_project
```

The preparation compares every original source, header and wrapper with its accepted job's input hashes before writing stage-local copies. It uses the Stage 2 header rewrite and checks each generated header against its geometry-specific executed RTL receipt. It also checks the explicit modified RTL inventory and all matched CAD setup fields. Read the generated `results/experiments/post-x5/stage-8/inputs/` manifests for the recipe-independent hashes.

## Live run

```sh
cat build/experiments/post-x5/stage-8/a01/queue.json
tail -n 16 build/experiments/post-x5/stage-8/a01/supervisor.log
python3 tools/nthu_synth.py status 20261202T131500Z-51b69a0208a4
```

The first new core is 8 KiB. The fresh smoke `20261202T131204Z-1727d84c2017` succeeded, fetched and passed strict reports. Its original commands were:

```sh
python3 tools/nthu_synth.py submit --config synth/configs/smoke.json --dry-run
python3 tools/nthu_synth.py submit --config synth/configs/smoke.json
python3 tools/nthu_synth.py fetch 20261202T131204Z-1727d84c2017
```

The smoke qualifies only the matching course setup and this licensed flow. Site library and credentials stay on the server/user account. The serial supervisor is running on the Mac under a sleep assertion. If it terminates, inspect `queue.json`, `queue-error.json` when present, the immutable `*.submit.log` files and the current remote job's status. Once connectivity is restored, this command continues the same attempt:

```sh
/usr/bin/caffeinate -i python3 -u -m tools.cvw.post_x5.stage8.queue \
  --attempt build/experiments/post-x5/stage-8/a01 --archive ../arch_project \
  --smoke-job 20261202T131204Z-1727d84c2017 --clock-sweep
```

The local queue lock excludes duplicate supervisors. The worker's existing course-account lock serializes mapping. Each review claims the same lock while running an independently launched DC on the same final DDC. A durable local submit intent without a unique ID, lost remote worker identity, or incomplete reload requires inspection. Leave all locks and job directories in place. A resumed supervisor inspects known job IDs and fetches terminal states. A core requires strict closure, an unchanged checkpoint, reloaded netlist checks, matching area/slack and reloaded SDC. Each new primary must also match all historical SDC commands. Diagnostic artifacts stay in the worktree's `synth/results/<job-id>` with large DDCs remaining on ws24.

The primary order is 8, 64 and 32 KiB at 25 ns. After all three qualify, the bounded optional cohort uses 22.5 and 20 ns on default B0 and X4, in that order at each period. Two additional 22.5 and 20 ns points on the selected 64 KiB X4 use the same limits, after the default sweep. When a previous supervisor used the original four-point optional plan, resume the same locked queue once it exits to process the two added cells. Each submission retains the existing single-core, 16 CPU-hour, 24 wall-hour and 16 GiB limits.

## Regenerate tables, figures and reciprocal review

```sh
python3 -m tools.cvw.post_x5.stage8.results --archive ../arch_project --integration ../arch_project-stages5-8
/opt/anaconda3/envs/cnn-lob/bin/python -m tools.cvw.post_x5.stage8.plots
python3 -m tools.cvw.post_x5.stage8.publish
python3 -m tools.cvw.post_x5.stage8.review_stage6 --stage6 ../arch_project-stage6 \
  --out build/experiments/post-x5/stage-8/a01/independent-stage6-recheck.json
cmp build/experiments/post-x5/stage-8/a01/independent-stage6-recheck.json \
  results/experiments/post-x5/stage-8/receipts/stage6-full-review.json
```

The Stage 6 peer audit reads complete raw Spike PC histograms, compares each executed instruction word to the linked ELF, recomputes all custom/post-increment/bank retirements and the two replay rankings, and verifies both full-model attempts for the selected layer policy. The immutable primary controls and negative zero-point case are included. In the reciprocal direction, B's Stage 8 control review recomputed the partition from local hierarchy columns, checked the frozen candidate input sets, and identified a final-checkpoint dictionary key error prior to first candidate reload. The corrected lookup was exercised against the fresh smoke and both historical final DDC records.
