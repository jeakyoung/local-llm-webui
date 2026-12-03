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

echo "==> Pulling model: ${MODEL}"
ollama pull "${MODEL}"

echo "==> Starting Open WebUI"
docker compose up -d

echo
echo "Done. Open WebUI: http://localhost:38080"
echo "Model running: ${MODEL}"
