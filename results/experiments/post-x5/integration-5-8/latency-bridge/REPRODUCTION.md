# Scheduled memory-latency bridge

The selected Stage 6 policy is `layer`, with 29 pointwise nodes using the Stage 4 4×2 geometry and three retaining 2×4. Its exact scheduled ELF is `74167b16afd184965b8ef7f1d1797078217f8e87ee57a01dfe250524caf70029`. Its independently repeated Spike capture is `b3d51862d158fbe4a4236f6d45c53a84b765e13bc226c6af3c77f699c3fdfe48`. The same binary runs at both 16 and 64 KiB and all delays. Integration changes neither the frozen schedule nor the original Wally cache/bus configuration.

## Check the committed data

From the merged repository root, run the following command. It uses only published evidence and Python 3.10 or newer.

```sh
bridge=results/experiments/post-x5/integration-5-8/latency-bridge
(cd "$bridge" && shasum -a 256 -c SHA256SUMS)
python3 tools/cvw/post_x5/stage7/bridge_results.py check-published "$bridge"
```

The verifier binds the chosen Stage 6 ELF, capture, linked 64-unit instruction counts and individual custom forms to the upstream selection. It checks each new simulator against the corresponding Stage 7 build manifest and the RAM wait protocol. It independently checks raw output, custom and bank counts, full/operator events, application/testbench exit, each zero-control identity, every matched CSV contrast and the repeat. The verifier regenerates `scheduled_latency.csv`, `scheduled_latency_operators.csv` and `bridge_manifest.json` in a temporary folder and compares their bytes with the committed files. It requires all eight nominal points and the 64 KiB, L=20 repeat. The two stock zero anchors sit under `anchors/`. The new 5/10/20 raw receipts sit under `receipts/`. The original zero RAM-wait observer and completed-write-strobe columns are empty because the stock simulator did not emit those extra fields. All Stage 1 counters are present for zero as usual.

## Rerun measurements

Follow the Stage 7 reproduction guide to obtain its qualified WSL RAM builds, the exact pinned Wally/Verilator source and passing directed fixtures. This bridge used a separate WSL namespace, `/home/mat/code/arch_project-post-x5-s7-bridge-20261202-a01`. The 16 KiB stock anchor came from Stage 6's `layer-a01`, and the 64 KiB stock anchor comes from the Section 9 zero-latency cache/schedule bridge.

`source_inventory.json` gives the measured runner SHA-256 values and their byte-identical source paths and Git revisions for both geometries. Stage the reviewed export and runner in new private directories. The export tool reopens and checks the independent Spike capture before transferring and rechecking the exact six exported files. Use an unused path and attempt names for a new run.

```sh
s=tools/cvw/post_x5/stage7
work=build/experiments/post-x5/stage-7
host=mateu@100.120.151.72
b=/home/mat/code/arch_project-post-x5-s7-bridge-reproduction
python3 "$s/stage_bridge_inputs.py" ../arch_project-stage6/build/experiments/post-x5/stage-6 "$host" "$b" "$work/bridge-exports-reproduction.json" layer
python3 "$s/remote.py" "$host" "$b/runner" "$s"/{bridge.py,full.py,build.py}
```

On WSL, bind each zero to its accepted upstream raw `runs/` directory and the matching Stage 7/stock cross-observer control. Supply the direct paths to the two stock mixed controls. In the measured run the 16 KiB stock control was Stage 4 `mixed-wsl-a01`, and the 64 KiB stock control was Stage 5 `mixed-64-a01`.

```bash
q=/home/mat/code/arch_project-post-x5-s7-20261202-a01
b=/home/mat/code/arch_project-post-x5-s7-bridge-reproduction
elf=74167b16afd184965b8ef7f1d1797078217f8e87ee57a01dfe250524caf70029
capture=b3d51862d158fbe4a4236f6d45c53a84b765e13bc226c6af3c77f699c3fdfe48
for k in 16 64; do
  if test "$k" = 16; then
    stock="$b/candidates/layer-k16/zero"
    ctrl=/home/mat/code/arch_project-post-x5-s4-full-20261202/attempts/mixed-wsl-a01/runs
  else
    stock=/home/mat/code/arch_project-post-x5-integration-5-8-a01/attempts/layer-64-a01/runs
    ctrl=/home/mat/code/arch_project-post-x5-s5-joint-a01/attempts/mixed-64-a01/runs
  fi
  args=(python3 "$b/runner/bridge.py" "$b" "$q" "$q/proofs-a02" "$b/exports/layer" "$stock" layer "$k")
  ids=(--elf-sha256 "$elf" --capture-id "$capture")
  zero="layer-k$k-l0-a01"
  "${args[@]}" 0 "$zero" "${ids[@]}" --equivalence "$q/attempts/mixed-k$k-l0-a01/runs" "$ctrl"
  for l in 20 10 5; do
    "${args[@]}" "$l" "layer-k$k-l$l-a01" "${ids[@]}" --zero-attempt "$zero"
  done
  if test "$k" = 64; then
    "${args[@]}" 20 layer-k64-l20-a02 "${ids[@]}" --zero-attempt "$zero" --repeat-of layer-k64-l20-a01
  fi
done
```

Before running that WSL loop, copy the 16 KiB stock `run.json`, `metrics.json`, `events.json`, custom/bank JSONs, `output.bin` and `simulation.log` into `$b/candidates/layer-k16/zero`. Those bytes are retained under `anchors/layer-k16/runs`. The host budget was six full simulations across all namespaces. The 64 KiB queue reserved slots for all remaining independent attempts (up to four), the stock zero or its repeat, and the active 16 KiB chain. It released these reservations as the corresponding receipts passed. The actual 64 KiB controller is `tools/cvw/post_x5/stage7/bridge64_queue.py`.

For fresh receipts, use `bridge_results.py fetch HOST PROJECT DEST ATTEMPT...` and copy the two validated stock raw run directories to `DEST/anchors/layer-k16/runs` and `DEST/anchors/layer-k64/runs`. Generate the tables with `bridge_results.py verify DEST PRIVATE_STAGE6_BUILD DEST/anchors/layer-k16/runs --zero64 DEST/anchors/layer-k64/runs`. This command independently opens the archived Spike captures. Then run `check-published` above.

The measured 64 KiB controller admits the two L=20 inferences into separate attempt directories as soon as capacity permits. The repeat publishes its result only after the nominal inference finishes and their complete event, custom-counter and oracle bytes match. The sequential manual commands apply the same comparison.

## Measured scheduled inference

All eight nominal full-model measurements matched 165,948,342 Spike retirements, all 64 linked operator windows and the canonical 1,000 output bytes.

| Additional wait per beat | 16 KiB cycles | 64 KiB cycles | 16/64 KiB cycle speedup | Scheduling savings at 16 KiB | Scheduling savings at 64 KiB |
|---:|---:|---:|---:|---:|---:|
| 0 | 206,417,543 | 198,024,445 | 1.042× | 21,768,243 | 21,778,355 |
| 5 | 289,389,428 | 247,346,179 | 1.170× | 21,772,634 | 21,738,590 |
| 10 | 372,476,188 | 296,780,619 | 1.255× | 21,777,314 | 21,698,950 |
| 20 | 538,649,708 | 395,649,499 | 1.361× | 21,786,674 | 21,619,670 |

The 16-to-64 KiB comparison holds the complete scheduled ELF fixed. Scheduling savings are cycles saved against the frozen Stage 4 mixed ELF at the same capacity and wait. At 20 added waits, the scheduled 16 KiB and 64 KiB inferences recorded 332,347,040 and 197,737,760 RAM wait edges. Across all six positive cells, RAM wait edges equaled the accepted read and write beat count multiplied by the configured delay. Their respective slowdowns relative to their own stock zero were 2.610× and 1.998×.

The independent 64 KiB, 20-wait repeat again took 395,649,499 cycles. The complete event streams, all custom and bank counters and projected output bytes matched the nominal run. Its event SHA-256 is `0500dc6e36ffbdbb61bc028a46777a6996eaa72667b3a30ba5baeaebda21c0ac`.
