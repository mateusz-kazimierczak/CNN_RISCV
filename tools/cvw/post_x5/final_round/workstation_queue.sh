#!/bin/sh
# Runs from a private queue directory directly under the synthesis job root.
set -eu
umask 077
queue=$(pwd -P)
root=$(dirname "$queue")
home=$(cd "$HOME" && pwd -P)
case "$root" in "$home"/*) ;; *) exit 64 ;; esac
mkdir .runner-active
trap 'rmdir "$queue/.runner-active"' 0
trap 'exit 143' 15
test "$(hostname)" = "$(cat host)"
sha256sum -c hashes.sha256

note() {
    printf '%s %s %s\n' "$(date -u +%FT%TZ)" "$1" "$2" | tee -a "$queue/progress.log"
}

wait_for_job() {
    job=$1
    last=''
    while :; do
        state=$(cat "$job/status/state")
        if [ "$state" != "$last" ]; then note "${job##*/}" "$state"; last=$state; fi
        case "$state" in
            SUCCEEDED|FAILED) return ;;
            RUNNING)
                pid=$(cat "$job/status/worker_pid")
                case "$pid" in *[!0-9]*|'') exit 65 ;; esac
                if [ "$(cat "$job/status/hostname")" != "$(hostname)" ] ||
                   [ "$(readlink "/proc/$pid/cwd" 2>/dev/null || :)" != "$job" ] ||
                   [ "$(awk '{print $22}' "/proc/$pid/stat" 2>/dev/null || :)" != "$(cat "$job/status/process_start")" ]; then
                    # A worker can exit between reading state and reading /proc.
                    state=$(cat "$job/status/state")
                    case "$state" in SUCCEEDED|FAILED) continue ;; esac
                    note "${job##*/}" 'INTERRUPTED: inspect the worker and existing lock'
                    exit 65
                fi ;;
            *) exit 65 ;;
        esac
        sleep 30
    done
}

review_job() (
    cd "$1"
    . scripts/home_guard.sh
    review=diagnostics/stage8-reload-a01
    if [ -d "$review" ]; then
        test "$(cat "$review/exit_code")" = 0
        return
    fi
    expected=$(awk -F '\t' '$1 == "20-final" && $2 == "checkpoints/20-final.ddc" {print $4}' reports/checkpoints.tsv)
    test "${#expected}" -eq 64
    mkdir -p diagnostics
    mkdir "$review"
    cd "$review"
    mkdir -p logs cache/alib tmp scripts
    cp "$queue/review/"* scripts/
    sha256sum ../../checkpoints/20-final.ddc > before.sha256
    test "$(cut -d' ' -f1 before.sha256)" = "$expected"
    mkdir "$root/.active"
    printf '%s\n' "$(pwd -P)" > "$root/.active/owner"
    trap 'rc=$?; trap - 0; printf "%s\n" "$rc" > exit.tmp; mv exit.tmp exit_code; rm "$root/.active/owner"; rmdir "$root/.active"; exit "$rc"' 0
    . ../../scripts/limits.sh
    timeout 3600 nice -n 10 /usr/bin/tcsh -f scripts/environment.csh > dc.log 2>&1
    sha256sum -c before.sha256 > after.log
    grep -qx REVIEW_COMPLETE dc.log
)

while read -r label id; do
    case "$id" in *[!0-9TZabcdef-]*|'') exit 65 ;; esac
    job="$root/$id"
    test ! -L "$job"
    state=$(cat "$job/status/state")
    if [ "$state" = STAGED ]; then
        test "$label" != predecessor
        test ! -e "$root/.active"
        note "$id" "LAUNCH $label"
        (
            cd "$job"
            . scripts/home_guard.sh
            mkdir status/.launch-claimed
            /bin/sh scripts/worker.sh > logs/launcher.log 2>&1
        ) || :
    fi
    wait_for_job "$job"
    # The worker publishes terminal state just before releasing the account lock.
    retry=0
    while [ -d "$root/.active" ] && [ "$(cat "$root/.active/owner" 2>/dev/null || :)" = "$job" ] && [ "$retry" -lt 10 ]; do
        sleep 1
        retry=$((retry + 1))
    done
    test ! -e "$root/.active"
    if [ "$(cat "$job/status/state")" = SUCCEEDED ]; then
        note "$id" RELOADING
        review_job "$job"
        note "$id" RELOAD_PASS
    else
        test "$(cat "$job/status/exit_code")" != 75
    fi
done < jobs.tsv
note queue COMPLETE
