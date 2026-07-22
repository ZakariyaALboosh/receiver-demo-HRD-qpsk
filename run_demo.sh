#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
cd "$PROJECT_DIR"

mkdir -p reference flowgraphs scripts data results
: > results/execution.log
exec > >(tee -a results/execution.log) 2>&1

echo "== X-band synthetic physical-layer receiver demo =="
echo "Project: $PROJECT_DIR"
echo "Started: $(date -u +%Y-%m-%dT%H:%M:%SZ)"

if ! command -v grcc >/dev/null 2>&1 && [[ -x /root/miniconda3/bin/grcc ]]; then
    export PATH="/root/miniconda3/bin:$PATH"
fi

for command_name in git grcc gnuradio-config-info; do
    if ! command -v "$command_name" >/dev/null 2>&1; then
        echo "ERROR: required command is unavailable: $command_name" >&2
        echo "Install GNU Radio 3.10 and gr-satellites, then rerun ./run_demo.sh." >&2
        exit 1
    fi
done

GRCC_PATH="$(command -v grcc)"
GR_BIN_DIR="$(dirname "$GRCC_PATH")"
if [[ -x "$GR_BIN_DIR/python3" ]]; then
    PYTHON="$GR_BIN_DIR/python3"
else
    PYTHON="$(command -v python3)"
fi

ensure_reference_checkout() {
    local path="$1"
    local url="$2"
    if git -C "$path" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
        return
    fi
    if [[ -f .gitmodules ]] && git config -f .gitmodules --get-regexp '^submodule\..*\.path$' | grep -Fq "$path"; then
        git submodule update --init --depth 1 -- "$path"
    else
        git clone --depth 1 "$url" "$path"
    fi
}

ensure_reference_checkout reference/X-Band-Decoders https://github.com/altillimity/X-Band-Decoders.git
ensure_reference_checkout reference/gr-satellites https://github.com/daniestevez/gr-satellites.git

GNU_RADIO_VERSION="$(gnuradio-config-info --version)"
echo "GNU Radio version: $GNU_RADIO_VERSION"
"$PYTHON" - <<'PY'
import satellites
from gnuradio import gr

print(f"GNU Radio Python loaded: {gr.__file__}")
print(f"gr-satellites loaded: True ({satellites.__file__})")
PY

if [[ ! -f "$GR_BIN_DIR/../share/gnuradio/grc/blocks/satellites_doppler_correction.block.yml" ]]; then
    echo "ERROR: gr-satellites imports, but its Doppler Correction GRC definition was not found." >&2
    exit 1
fi

echo "X-Band-Decoders commit: $(git -C reference/X-Band-Decoders rev-parse HEAD)"
echo "gr-satellites commit: $(git -C reference/gr-satellites rev-parse HEAD)"

echo "== Generate opposite-sign Doppler profiles =="
"$PYTHON" -u scripts/generate_profiles.py

echo "== Compile GRC flowgraphs =="
grcc -o flowgraphs flowgraphs/synthetic_qpsk_tx.grc
grcc -o flowgraphs "flowgraphs/HRD Demodulator.grc"

echo "== Run generated synthetic transmitter =="
"$PYTHON" -u flowgraphs/synthetic_qpsk_tx.py
IQ_BYTES="$(stat -c %s data/synthetic_iq.s16)"
if [[ "$IQ_BYTES" -ne 20000000 ]]; then
    echo "ERROR: expected a 20,000,000-byte IQ file, got $IQ_BYTES bytes." >&2
    exit 1
fi
echo "Generated IQ: data/synthetic_iq.s16 ($IQ_BYTES bytes; 5,000,000 complex samples)"

echo "== Run generated published receiver =="
export QT_QPA_PLATFORM=offscreen
export XDG_RUNTIME_DIR=/tmp/xband-receiver-qt-runtime
mkdir -p "$XDG_RUNTIME_DIR"
chmod 700 "$XDG_RUNTIME_DIR"

"$PYTHON" -u flowgraphs/hrd_demod.py &
RECEIVER_PID=$!
EXPECTED_CAPTURE_BYTES=40000000
DEADLINE=$((SECONDS + 120))
PREVIOUS_SOFT_BYTES=-1
STABLE_POLLS=0

while kill -0 "$RECEIVER_PID" 2>/dev/null; do
    BEFORE_BYTES="$(stat -c %s results/before_doppler.c64 2>/dev/null || echo 0)"
    AFTER_BYTES="$(stat -c %s results/after_doppler.c64 2>/dev/null || echo 0)"
    SOFT_BYTES="$(stat -c %s results/recovered_soft_symbols.i8 2>/dev/null || echo 0)"

    if [[ "$BEFORE_BYTES" -eq "$EXPECTED_CAPTURE_BYTES" && "$AFTER_BYTES" -eq "$EXPECTED_CAPTURE_BYTES" && "$SOFT_BYTES" -gt 0 ]]; then
        if [[ "$SOFT_BYTES" -eq "$PREVIOUS_SOFT_BYTES" ]]; then
            STABLE_POLLS=$((STABLE_POLLS + 1))
        else
            STABLE_POLLS=0
        fi
        if [[ "$STABLE_POLLS" -ge 3 ]]; then
            echo "Receiver reached EOF; closing retained Qt event loop gracefully."
            kill -INT "$RECEIVER_PID"
            break
        fi
    fi
    PREVIOUS_SOFT_BYTES="$SOFT_BYTES"

    if [[ "$SECONDS" -ge "$DEADLINE" ]]; then
        echo "ERROR: receiver did not finish processing within 120 seconds." >&2
        kill -TERM "$RECEIVER_PID" 2>/dev/null || true
        wait "$RECEIVER_PID" || true
        exit 1
    fi
    sleep 1
done

set +e
wait "$RECEIVER_PID"
RECEIVER_STATUS=$?
set -e
if [[ "$RECEIVER_STATUS" -ne 0 ]]; then
    echo "ERROR: generated receiver exited with status $RECEIVER_STATUS." >&2
    exit "$RECEIVER_STATUS"
fi

stat -c '%n %s bytes' \
    results/before_doppler.c64 \
    results/after_doppler.c64 \
    results/recovered_soft_symbols.i8

echo "== Plot and verify results =="
"$PYTHON" -u scripts/plot_results.py
"$PYTHON" - <<'PY'
import json
from pathlib import Path

metrics = json.loads(Path("results/metrics.json").read_text())
if not metrics["doppler_visibly_centered"]:
    raise SystemExit("Doppler centering acceptance check failed")
if not metrics["four_qpsk_clusters_recovered"]:
    raise SystemExit("Four-cluster QPSK acceptance check failed")
print("Acceptance checks passed.")
PY

echo "== Generated outputs =="
find data results -maxdepth 1 -type f -printf '%p %s bytes\n' | sort
echo "Completed: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
