# Qwen4-35B-A3B — Gufo Runtime `0.40.0` (AMD Strix Halo `gfx1151`)

Stack Podman Compose ottimizzato basato su `ghcr.io/gufo-org/toolboxes/gufo-runtime:0.40.0` (PR `#1614` per `qwen4_35b_a3b`) su **AMD Ryzen AI MAX+ 395 / Radeon 8060S (`gfx1151`, 128 GB UMA)**.

---

## Ottimizzazioni Principali (`0.0.0.0`, 256K per sessione)

- **Contesto `262144` (256K) per sessione (`--sessions 2` di default)**: in Gufo `--context` è per-sessione (non diviso tra le sessioni). Puoi aumentare `GUFO_SESSIONS=4` in [`.env`](file:///home/byspy/bosgame-ai/qwen4/qwen4-35B-A3B-gufo/.env) per più subagenti paralleli.
- **MTP integrato (`--speculative mtp`)**: usa il layer MTP `blk.40` dentro `UD-Q4_K_XL` (~82.1 tok/s in decode, >3.100–3.300 tok/s in prefill fino a 32K+).
- **Prompt Cache RAM + NVMe**: RAM automatica (fino a 32 GiB) + cache persistente su disco NVMe in `./cache` (64 GiB).
- **Visione multimodale nativa**: `--mmproj /models/mmproj-BF16.gguf`.
- **API OpenAI + Anthropic Messages**: `/v1/chat/completions`, `/v1/responses` e `/v1/messages` sulla porta `8738`.
- **Riuso pesi**: monta `/home/byspy/bosgame-ai/models/llama.cpp/Qwen4-35B-A3B-GGUF` (condiviso con `qwen4-35B-A3B-llama`).

---

## Avvio Rapido

```bash
cd /home/byspy/bosgame-ai/qwen4/qwen4-35B-A3B-gufo

# 1. Inizializza .env (i pesi UD-Q4_K_XL e mmproj-BF16 sono gia presenti!)
make init

# 2. Avvia Gufo (0.0.0.0:8738) e WebUI (0.0.0.0:3012)
make up

# 3. Controlla lo stato e i log
make logs-gufo
```

---

## Porte e Servizi

| Servizio | Porta Host | Porta Container | Descrizione |
|---|---|---|---|
| **API Gufo `0.40.0`** | `8738` | `8738` | OpenAI + Anthropic Messages `/v1/messages`, `/ready`, `/slots`, `/metrics` |
| **WebUI (`nginx` + `llama-ui`)** | `3012` | `80` | Web chat multimodale con streaming SSE |

---

## File del Progetto

- [`compose.yaml`](file:///home/byspy/bosgame-ai/qwen4/qwen4-35B-A3B-gufo/compose.yaml): orchestrazione `gufo` e `webui`.
- [`.env.example`](file:///home/byspy/bosgame-ai/qwen4/qwen4-35B-A3B-gufo/.env.example): configurazione completa (contesto, sessioni, cache RAM/NVMe, sampling Qwen4).
- [`scripts/entrypoint.sh`](file:///home/byspy/bosgame-ai/qwen4/qwen4-35B-A3B-gufo/scripts/entrypoint.sh): avvio `gufo serve llm` per `0.40.0`.
- [`webui/nginx.conf.template`](file:///home/byspy/bosgame-ai/qwen4/qwen4-35B-A3B-gufo/webui/nginx.conf.template): reverse proxy Nginx con resolver DNS dinamico.
- [`tools/download.sh`](file:///home/byspy/bosgame-ai/qwen4/qwen4-35B-A3B-gufo/tools/download.sh): download `UD-Q4_K_XL` + `mmproj-BF16` con token HF.
- [`tools/memory.py`](file:///home/byspy/bosgame-ai/qwen4/qwen4-35B-A3B-gufo/tools/memory.py): diagnostica memoria UMA e sessioni.
- [`tools/bench.py`](file:///home/byspy/bosgame-ai/qwen4/qwen4-35B-A3B-gufo/tools/bench.py): benchmark streaming, prefix cache, parallelo e visione.
- [`Makefile`](file:///home/byspy/bosgame-ai/qwen4/qwen4-35B-A3B-gufo/Makefile): tutti i comandi operativi.
