#!/usr/bin/env bash
set -euo pipefail

MODEL="${1:-qwen3:8b}"

echo "==> Checking Ollama installation"
if ! command -v ollama >/dev/null 2>&1; then
  echo "Ollama not found, installing..."
  curl -fsSL https://ollama.com/install.sh | sh
else
  echo "Ollama already installed: $(ollama --version)"
fi

echo "==> Checking Docker installation"
if ! command -v docker >/dev/null 2>&1; then
  echo "Docker is required but not installed. Install Docker first (e.g. https://docs.docker.com/engine/install/ubuntu/) and re-run this script."
  exit 1
fi

OLLAMA_CONTEXT_LENGTH="${OLLAMA_CONTEXT_LENGTH:-16384}"
if command -v systemctl >/dev/null 2>&1 && systemctl is-enabled ollama >/dev/null 2>&1; then
  echo "==> Setting Ollama context length to ${OLLAMA_CONTEXT_LENGTH}"
  sudo mkdir -p /etc/systemd/system/ollama.service.d
  printf '[Service]\nEnvironment="OLLAMA_CONTEXT_LENGTH=%s"\n' "${OLLAMA_CONTEXT_LENGTH}" | sudo tee /etc/systemd/system/ollama.service.d/override.conf >/dev/null
  sudo systemctl daemon-reload
  sudo systemctl restart ollama
fi

echo "==> Pulling model: ${MODEL}"
ollama pull "${MODEL}"

echo "==> Starting Open WebUI + agent runtime"
OLLAMA_MODEL="${MODEL}" docker compose up -d --build

echo
echo "Done. Open WebUI: http://localhost:38080"
echo "Agent runtime (OpenAI-compatible): http://localhost:38081/v1"
echo "Model running: ${MODEL}"
