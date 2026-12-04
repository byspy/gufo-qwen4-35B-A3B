-include .env
export

COMPOSE ?= podman compose

.PHONY: init pull download download-check download-mtp hf-whoami up down restart stop start \
        logs logs-gufo logs-server logs-webui status health ready models slots devices version memory bench update help

init:
	@test -f .env || cp .env.example .env
	@mkdir -p "$${GUFO_CACHE_DIR_HOST:-./cache}"
	@mkdir -p "$${GUFO_MODELS_DIR:-/home/byspy/bosgame-ai/models/llama.cpp/Qwen4-35B-A3B-GGUF}"
	@echo "Configurazione pronta (.env). Esegui 'make up' (o 'make download && make up' se non hai gia i pesi)."

pull:
	$(COMPOSE) pull

download: init
	@./tools/download.sh --q4

download-check: init
	@./tools/download.sh --q4 --dry-run

download-mtp: init
	@./tools/download.sh --mtp

hf-whoami: init
	@HF_TOKEN="$${HF_TOKEN:-$$(tr -d '[:space:]' < "$${HF_TOKEN_FILE:-/home/byspy/huggingface.txt}")}" \
		"$$(command -v hf || echo $${HOME}/.local/bin/hf)" auth whoami

up: init
	$(COMPOSE) up -d

down:
	$(COMPOSE) down

restart:
	$(COMPOSE) restart

stop:
	$(COMPOSE) stop

start:
	$(COMPOSE) start

logs:
	$(COMPOSE) logs -f --tail=200

logs-gufo:
	$(COMPOSE) logs -f --tail=200 gufo

logs-server: logs-gufo

logs-webui:
	$(COMPOSE) logs -f --tail=200 webui

status:
	$(COMPOSE) ps

health:
	@curl --fail --silent --show-error http://127.0.0.1:$${GUFO_API_PORT:-8738}/health | jq . 2>/dev/null || curl --fail --silent --show-error http://127.0.0.1:$${GUFO_API_PORT:-8738}/health
	@echo

ready:
	@curl --fail --silent --show-error http://127.0.0.1:$${GUFO_API_PORT:-8738}/ready | jq . 2>/dev/null || curl --fail --silent --show-error http://127.0.0.1:$${GUFO_API_PORT:-8738}/ready
	@echo

models:
	@curl --fail --silent --show-error http://127.0.0.1:$${GUFO_API_PORT:-8738}/v1/models | jq . 2>/dev/null || curl --fail --silent --show-error http://127.0.0.1:$${GUFO_API_PORT:-8738}/v1/models
	@echo

slots:
	@curl --fail --silent --show-error http://127.0.0.1:$${GUFO_API_PORT:-8738}/slots | jq . 2>/dev/null || curl --fail --silent --show-error http://127.0.0.1:$${GUFO_API_PORT:-8738}/slots
	@echo

devices:
	@podman run --rm \
		--device /dev/kfd --device /dev/dri --group-add keep-groups \
		--security-opt seccomp=unconfined --ulimit memlock=-1:-1 \
		"$${GUFO_IMAGE:-ghcr.io/gufo-org/toolboxes/gufo-runtime:0.40.0}" \
		sh -c 'gufo --version | grep -E "gufo version|qwen4"'

version:
	@podman run --rm "$${GUFO_IMAGE:-ghcr.io/gufo-org/toolboxes/gufo-runtime:0.40.0}" gufo --version

memory:
	@python3 tools/memory.py

bench:
	@python3 tools/bench.py $(ARGS)

update:
	@echo "Aggiornamento immagini Gufo e WebUI..."
	$(COMPOSE) pull
	$(COMPOSE) down
	$(COMPOSE) up -d
	@echo "Aggiornamento completato. Per seguire i log: make logs-gufo"

help:
	@echo "Comandi disponibili:"
	@echo "  make init             - Crea .env da .env.example e prepara le cartelle"
	@echo "  make pull             - Scarica le immagini container (gufo-runtime:0.40.0 + nginx)"
	@echo "  make download         - Scarica UD-Q4_K_XL + mmproj-BF16 (riusa quelli gia scaricati)"
	@echo "  make download-check   - Dry-run verifica token HF e file"
	@echo "  make up / down        - Avvia o ferma Gufo (8738) + WebUI (3012)"
	@echo "  make logs-gufo        - Segue i log di Gufo"
	@echo "  make status / ready   - Stato container ed endpoint /ready"
	@echo "  make health / models  - Controlla /health e /v1/models"
	@echo "  make slots            - Controlla le sessioni GPU attive"
	@echo "  make devices / version- Verifica estensione qwen4_35b_a3b e versione Gufo"
	@echo "  make memory           - Diagnostica PSS, VRAM/GTT e cache"
	@echo "  make bench            - Benchmark (usa ARGS=\"--parallel 4\" o ARGS=\"--vision\")"
