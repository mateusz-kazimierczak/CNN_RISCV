#!/usr/bin/env bash
# Prepare a fresh Stage 5 WSL project from read-only accepted Stage 2/4 inputs.
set -euo pipefail
project=${1:?new project} s2=${2:?stage 2 project} s4=${3:?stage 4 project}
mkdir "$project"
cd "$project"
mkdir -p hardware overlays inputs fixtures attempts fixture-elf
cp -a "$s2"/{tools,rtl,tflm,.deps} hardware/
base="$s2/build/experiments/post-x5/stage-2/stage2-20261202-a01"
for k in 4 8 16 32 64; do
    cp "$base/fixtures/X5-d${k}k-w4-l64/smoke.elf" "fixture-elf/$k.elf"
    cp -a "$base/overlays/X5-d${k}k-w4-l64" "overlays/$k"
done
cp -a "$s4/inputs/"{2x4,4x2,mixed} inputs/
cp "$s2/build/cvw/x5-inputs/X5.elf" inputs/original-stage2.elf
