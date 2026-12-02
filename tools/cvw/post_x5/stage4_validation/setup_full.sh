#!/usr/bin/env bash
# WSL: copy the accepted Stage 1 X5 runner and built overlay into a private working directory.
set -euo pipefail
dest=${1:?stage 4 full-model directory}
project=${2:?verified Stage 1 project}
attempt=${3:?verified Stage 1 attempt}
base=$project/build/experiments/post-x5/stage-1/$attempt
mkdir "$dest/hardware"
cp -a "$project/.deps" "$project/tools" "$project/rtl" "$dest/hardware/"
cp -a "$base/overlays/X5" "$dest/hardware/overlay"
cp -a "$base/runs/X5" "$dest/hardware/reference"
