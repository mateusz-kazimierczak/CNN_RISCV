#!/usr/bin/env bash
# Start a fresh, matched, four-point macOS series using archived Stage 1 sources.
set -euo pipefail
ref=$(cd "${1:?archive repository}" && pwd)
exported=$(cd "${2:?verified Stage 3 export}" && pwd)
test ! -e "${3:?fresh attempt}"
mkdir -p "$3"
attempt=$(cd "$3" && pwd)
package=$(cd "$(dirname "$0")" && pwd)
for hw in X3 X4; do
    revision=06
    if [[ $hw == X4 ]]; then revision=05; fi
    source="$attempt/hardware-$hw"
    mkdir -p "$source/.deps" "$source/bin"
    tar xzf "$ref/build/experiments/post-x5/stage-1/source-attempt-$revision.tar.gz" -C "$source"
    ln -s "$ref/.deps/cvw" "$source/.deps/cvw"
    ln -s /opt/homebrew/Cellar/verilator/5.046 "$source/.deps/verilator"
    for command in objcopy nm objdump readelf; do
        ln -s "$ref/.deps/xpack-riscv/bin/riscv-none-elf-$command" "$source/bin/riscv64-unknown-elf-$command"
    done
    python3 "$package/stage3_diagnostic.py" "$source" "$ref" "$hw"
done
model(){
    local label=$1 hw=X3
    if [[ $label == X4 ]]; then hw=X4; fi
    python3 "$package/stage3_diagnostic.py" "$attempt/hardware-$hw" "$ref" "$label" \
      --export "$exported" --work "$attempt/$label" > "$attempt/$label.log" 2>&1
}
model X3 &
x3_pid=$!
model D1
wait "$x3_pid"
model D1-repeat &
d1_pid=$!
model X4
wait "$d1_pid"
