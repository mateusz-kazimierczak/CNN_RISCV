#!/usr/bin/env bash
# Run on WSL. Clone both validated profiling environments without writing to either.
set -euo pipefail
project=${1:?new project path}
x3=${2:?Stage 1 X3 project}
x4=${3:?Stage 1 X4 project}
x3_attempt=${4:?Stage 1 X3 attempt label}
x4_attempt=${5:?Stage 1 X4 attempt label}
mkdir -p "$project/hardware"
for hw in X3 X4; do
    src=$x3
    label=$x3_attempt
    if [[ $hw == X4 ]]; then src=$x4; label=$x4_attempt; fi
    base="$src/build/experiments/post-x5/stage-1/$label"
    dest="$project/hardware/$hw"
    mkdir "$dest"
    cp -a "$src/.deps" "$src/tools" "$src/rtl" "$dest/"
    cp -a "$base/overlays/$hw" "$dest/overlay"
    cp -a "$base/runs/$hw" "$dest/historical"
done
