#!/usr/bin/env bash
set -euo pipefail

REPO_ID="unsloth/Qwen4-35B-A3B-GGUF"
DEST_DIR="${GUFO_MODELS_DIR:-/home/byspy/bosgame-ai/models/llama.cpp/Qwen4-35B-A3B-GGUF}"

MODE="${1:---q4}"
DRY_RUN=0
if [ "${2:-}" = "--dry-run" ] || [ "${1:-}" = "--dry-run" ]; then
    DRY_RUN=1
    if [ "${1:-}" = "--dry-run" ]; then
        MODE="--q4"
    fi
fi

usage() {
    cat <<EOF
Uso: $0 [OPZIONE] [--dry-run]

Opzioni:
  --q4       Scarica UD-Q4_K_XL/* + mmproj-BF16.gguf (~34.6 GiB, default per Gufo 0.40.0)
  --mtp      Scarica anche lo sidecar MTP/mtp-Qwen4-35B-A3B-Q8_0.gguf (~1.87 GiB, opzionale)
  --mmproj   Scarica solo mmproj-BF16.gguf (~0.84 GiB)
  --dry-run  Verifica autenticazione HF e mostra i file senza scaricare
  --help     Mostra questo aiuto
EOF
}

if [ "${MODE}" = "--help" ] || [ "${MODE}" = "-h" ]; then
    usage
    exit 0
fi

# Carica il token Hugging Face senza mai stamparlo nei log
TOKEN_SOURCE="non impostato"
if [ -n "${HF_TOKEN:-}" ]; then
    TOKEN_SOURCE="ambiente (HF_TOKEN)"
else
    for cand_file in "${HF_TOKEN_FILE:-/home/byspy/huggingface.txt}" "/home/byspy/bosgame-ai/huggingface.md"; do
        if [ -r "${cand_file}" ]; then
            HF_TOKEN="$(python3 - "${cand_file}" <<'PY'
import sys
with open(sys.argv[1], "r", encoding="utf-8", errors="ignore") as f:
    for raw in f:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("HF_TOKEN="):
            line = line.split("=", 1)[1].strip()
        print(line.strip("\"'"), end="")
        break
PY
)"
            if [ -n "${HF_TOKEN}" ]; then
                export HF_TOKEN
                TOKEN_SOURCE="${cand_file}"
                break
            fi
        fi
    done
fi

HF_BIN=""
for cand in "$(command -v hf 2>/dev/null || true)" \
            "${HOME}/.local/bin/hf" \
            "$(command -v huggingface-cli 2>/dev/null || true)" \
            "${HOME}/.local/bin/huggingface-cli"; do
    if [ -n "${cand}" ] && [ -x "${cand}" ]; then
        HF_BIN="${cand}"
        break
    fi
done

if [ -z "${HF_BIN}" ]; then
    echo "ERRORE: CLI 'hf' o 'huggingface-cli' non trovata nel PATH o in ~/.local/bin." >&2
    echo "Installa con: curl -LsSf https://hf.co/cli/install.sh | bash -s" >&2
    exit 1
fi

if [ -z "${HF_TOKEN:-}" ]; then
    echo "AVVISO: HF_TOKEN non trovato; download anonimo." >&2
    TOKEN_INFO="anonimo (nessun token trovato)"
else
    HF_USER="$("${HF_BIN}" auth whoami 2>/dev/null | awk -F= '/^user=/{print $2; exit}' || true)"
    if [ -n "${HF_USER}" ]; then
        TOKEN_INFO="autenticato (${HF_USER}, da ${TOKEN_SOURCE})"
    else
        TOKEN_INFO="presente da ${TOKEN_SOURCE} (verifica whoami non riuscita)"
    fi
fi

INCLUDES=()
DESC=""
case "${MODE}" in
    --q4)
        INCLUDES=("UD-Q4_K_XL/*" "mmproj-BF16.gguf")
        DESC="UD-Q4_K_XL + mmproj-BF16 (~34.6 GiB)"
        ;;
    --mtp)
        INCLUDES=("MTP/mtp-Qwen4-35B-A3B-Q8_0.gguf")
        DESC="MTP/mtp-Qwen4-35B-A3B-Q8_0.gguf (~1.87 GiB)"
        ;;
    --mmproj)
        INCLUDES=("mmproj-BF16.gguf")
        DESC="mmproj-BF16.gguf (~0.84 GiB)"
        ;;
    *)
        echo "Opzione sconosciuta: ${MODE}" >&2
        usage >&2
        exit 1
        ;;
esac

mkdir -p "${DEST_DIR}"

echo "=========================================================================="
echo " Download da Hugging Face: ${REPO_ID}"
echo " Contenuto    : ${DESC}"
echo " Destinazione : ${DEST_DIR}"
echo " Token HF     : ${TOKEN_INFO}"
echo " CLI          : ${HF_BIN}"
echo "=========================================================================="

INCLUDE_ARGS=()
for pat in "${INCLUDES[@]}"; do
    INCLUDE_ARGS+=(--include "${pat}")
done

EXTRA_DL_ARGS=()
if [ "${DRY_RUN}" = "1" ]; then
    EXTRA_DL_ARGS+=(--dry-run)
    echo "Modalita     : DRY-RUN (solo verifica autenticazione e lista file)"
    echo "=========================================================================="
fi

"${HF_BIN}" download "${REPO_ID}" "${INCLUDE_ARGS[@]}" "${EXTRA_DL_ARGS[@]}" --local-dir "${DEST_DIR}"

if [ "${DRY_RUN}" = "1" ]; then
    exit 0
fi

echo ""
echo "File GGUF presenti in ${DEST_DIR}:"
find "${DEST_DIR}" -maxdepth 2 -name '*.gguf*' -exec ls -lh {} + | sort
echo ""
echo "Download completato! Avvia con: make up"
