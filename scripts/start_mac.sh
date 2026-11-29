#!/usr/bin/env bash
# Build and run the FinAlly container. Safe to run repeatedly.
# Usage: scripts/start_mac.sh [--no-open]
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
IMAGE=finally
CONTAINER=finally
VOLUME=finally-data
PORT=8000
URL="http://localhost:${PORT}"

cd "$ROOT"

if [ ! -f .env ]; then
  cp .env.example .env
  echo "Created .env from .env.example. Add your OPENROUTER_API_KEY to enable chat."
fi

docker build -t "$IMAGE" .

# Replace any existing container (running or stopped)
docker rm -f "$CONTAINER" >/dev/null 2>&1 || true

docker run -d \
  --name "$CONTAINER" \
  -v "${VOLUME}:/app/db" \
  -p "${PORT}:8000" \
  --env-file .env \
  "$IMAGE" >/dev/null

echo "FinAlly is running at ${URL}"

if [ "${1:-}" != "--no-open" ]; then
  if command -v open >/dev/null 2>&1; then
    open "$URL" || true
  elif command -v xdg-open >/dev/null 2>&1; then
    xdg-open "$URL" >/dev/null 2>&1 || true
  fi
fi
