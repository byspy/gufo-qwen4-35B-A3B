#!/usr/bin/env bash
set -euo pipefail

# Passthrough per ispezione CLI o debug (es. `make version`, `make devices`)
if [ "$#" -gt 0 ]; then
    exec "$@"
fi

MODELS_DIR="/models"
MODEL_FILE="${GUFO_MODEL_FILE:-UD-Q4_K_XL/Qwen4-35B-A3B-UD-Q4_K_XL-00001-of-00002.gguf}"
MODEL_PATH="${MODELS_DIR}/${MODEL_FILE}"

if [ ! -f "${MODEL_PATH}" ]; then
    echo "==========================================================================" >&2
    echo "ERRORE: File modello non trovato: ${MODEL_PATH}" >&2
    echo "" >&2
    echo "Scarica UD-Q4_K_XL + mmproj-BF16.gguf con:" >&2
    echo "  make download" >&2
    echo "==========================================================================" >&2
    exit 1
fi

ARGS=(
    serve llm
    --host 0.0.0.0
    --port "${GUFO_API_PORT:-8738}"
    --sessions "${GUFO_SESSIONS:-2}"
    --model "${MODEL_PATH}"
    --served-model-name "${GUFO_MODEL_ALIAS:-Qwen4-35B-A3B}"
    --context "${GUFO_CTX:-262144}"
    --cache-ram-bytes "${GUFO_CACHE_RAM_BYTES:-0}"
    --cache-disk /cache
    --cache-disk-bytes "${GUFO_CACHE_DISK_BYTES:-68719476736}"
    --think "${GUFO_THINK:-on}"
    --reasoning-effort "${GUFO_REASONING_EFFORT:-high}"
    --preserve-thinking "${GUFO_PRESERVE_THINKING:-on}"
    --reasoning-budget "${GUFO_REASONING_BUDGET:--1}"
    --temperature "${GUFO_TEMPERATURE:-1.0}"
    --top-p "${GUFO_TOP_P:-0.95}"
    --top-k "${GUFO_TOP_K:-20}"
    --min-p "${GUFO_MIN_P:-0.0}"
    --presence-penalty "${GUFO_PRESENCE_PENALTY:-0.0}"
    --repeat-penalty "${GUFO_REPEAT_PENALTY:-1.0}"
    --log-level "${GUFO_LOG_LEVEL:-info}"
)

if [ "${GUFO_LOG_PROGRESS:-1}" = "1" ]; then
    ARGS+=(--log-progress)
fi

# --- Visione multimodale nativa ---
VISION_DESC="disabilitata"
if [ "${GUFO_VISION:-1}" = "1" ]; then
    MMPROJ_PATH="${MODELS_DIR}/${GUFO_MMPROJ_FILE:-mmproj-BF16.gguf}"
    if [ -f "${MMPROJ_PATH}" ]; then
        ARGS+=(--mmproj "${MMPROJ_PATH}")
        VISION_DESC="${GUFO_MMPROJ_FILE:-mmproj-BF16.gguf}"
    else
        echo "AVVISO: mmproj non trovato in ${MMPROJ_PATH}; avvio solo testo." >&2
        VISION_DESC="non trovato (${GUFO_MMPROJ_FILE:-mmproj-BF16.gguf})"
    fi
fi

# --- Speculative Decoding (MTP integrato blk.40 o sidecar) ---
SPEC_MODE="${GUFO_SPECULATIVE:-mtp}"
SPEC_DESC="disabilitato"
if [ -n "${SPEC_MODE}" ] && [ "${SPEC_MODE}" != "off" ] && [ "${SPEC_MODE}" != "none" ]; then
    ARGS+=(--speculative "${SPEC_MODE}")
    if [ -n "${GUFO_MTP_MODEL:-}" ]; then
        MTP_PATH="${MODELS_DIR}/${GUFO_MTP_MODEL}"
        if [ ! -f "${MTP_PATH}" ]; then
            echo "ERRORE: Sidecar MTP non trovato: ${MTP_PATH}" >&2
            exit 1
        fi
        ARGS+=(--mtp-model "${MTP_PATH}")
        SPEC_DESC="${SPEC_MODE} (sidecar=${GUFO_MTP_MODEL})"
    else
        SPEC_DESC="${SPEC_MODE} (MTP integrato blk.40)"
    fi
else
    ARGS+=(--speculative off)
fi

if [ -n "${GUFO_EXTRA_ARGS:-}" ]; then
    read -ra EXTRA_ARR <<< "${GUFO_EXTRA_ARGS}"
    ARGS+=("${EXTRA_ARR[@]}")
fi

mkdir -p /cache

echo "=========================================================================="
echo " Qwen4-35B-A3B — Gufo Runtime 0.40.0 (AMD Strix Halo / gfx1151)"
echo " Modello       : ${MODEL_FILE} (alias=${GUFO_MODEL_ALIAS:-Qwen4-35B-A3B})"
echo " Contesto/Sess : context=${GUFO_CTX:-262144} per sessione | sessions=${GUFO_SESSIONS:-2}"
echo " Visione       : ${VISION_DESC}"
echo " Speculative   : ${SPEC_DESC}"
echo " Prompt Cache  : RAM=${GUFO_CACHE_RAM_BYTES:-0} | Disk=/cache (${GUFO_CACHE_DISK_BYTES:-68719476736} B)"
echo " Reasoning     : think=${GUFO_THINK:-on} | effort=${GUFO_REASONING_EFFORT:-high} | preserve=${GUFO_PRESERVE_THINKING:-on}"
echo "=========================================================================="

exec gufo "${ARGS[@]}"
