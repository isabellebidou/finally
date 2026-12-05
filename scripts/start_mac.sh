#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CONTAINER_NAME="finally"
IMAGE_NAME="finally"

if ! command -v docker >/dev/null 2>&1; then
  echo "Docker is required to run FinAlly. Install Docker Desktop and try again." >&2
  exit 1
fi

docker build -t "$IMAGE_NAME" "$ROOT_DIR"

if docker container inspect "$CONTAINER_NAME" >/dev/null 2>&1; then
  docker rm -f "$CONTAINER_NAME" >/dev/null
fi

run_args=(run --detach --name "$CONTAINER_NAME" --publish 127.0.0.1:8000:8000 --mount source=finally-data,target=/app/db)
if [[ -f "$ROOT_DIR/.env" ]]; then
  run_args+=(--env-file "$ROOT_DIR/.env")
fi
run_args+=("$IMAGE_NAME")
docker "${run_args[@]}"

echo "FinAlly is running at http://127.0.0.1:8000"
echo "The finally-data Docker volume keeps your portfolio between launches."

if [[ "${OPEN_BROWSER:-0}" == "1" ]]; then
  if command -v open >/dev/null 2>&1; then
    open "http://127.0.0.1:8000"
  elif command -v xdg-open >/dev/null 2>&1; then
    xdg-open "http://127.0.0.1:8000"
  fi
fi
