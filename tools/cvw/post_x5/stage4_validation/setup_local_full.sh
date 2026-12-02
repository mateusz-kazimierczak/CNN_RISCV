#!/usr/bin/env bash
# macOS full-model control. Rebuild the frozen overlay and record its native simulator digest.
set -euo pipefail
project=${1:?fresh local full-model root}
original=${2:?absolute path to preserved Stage 1 checkout}
inputs=${3:?absolute directory of independent Stage 4 exports}
toolchain=${4:?absolute xPack toolchain directory}
verilator_prefix=${5:?absolute Verilator 5.046 prefix}
stage1=$original/build/experiments/post-x5/stage-1
hw=$project/hardware
mkdir -p "$project"
mkdir "$hw"
tar xzf "$stage1/source-attempt-05.tar.gz" -C "$hw"
cp -a "$stage1/local-preflight-2/X5" "$hw/overlay"
cp -a "$original/results/experiments/post-x5/stage-1/receipts/X5" "$hw/reference"
mkdir "$hw/.deps" "$hw/bin"
ln -s "$original/.deps/cvw" "$hw/.deps/cvw"
ln -s "$verilator_prefix" "$hw/.deps/verilator"
ln -s "$inputs" "$project/inputs"
for tool in nm objcopy objdump readelf; do
    ln -s "$toolchain/bin/riscv-none-elf-$tool" "$hw/bin/riscv64-unknown-elf-$tool"
done
export WALLY="$hw/overlay" RISCV="$hw/.deps" PATH="$verilator_prefix/bin:$PATH"
export SDKROOT="$(xcrun --show-sdk-path)"
gmake -C "$WALLY/sim/verilator" WALLYCONF=arch_project_xdwmac8 TESTBENCH=testbench JOBS=3 > "$hw/build.log" 2>&1
shasum -a 256 "$WALLY/sim/verilator/wkdir/arch_project_xdwmac8_testbench/Vtestbench"
