#!/usr/bin/env bash
set -euo pipefail

CONTAINER_NAME="finally"
if ! command -v docker >/dev/null 2>&1; then
  echo "Docker is required to stop FinAlly." >&2
  exit 1
fi

if ! docker container inspect "$CONTAINER_NAME" >/dev/null 2>&1; then
  echo "FinAlly is not running."
  exit 0
fi

docker stop --time 10 "$CONTAINER_NAME" >/dev/null
docker rm "$CONTAINER_NAME" >/dev/null
echo "FinAlly stopped. The finally-data volume was preserved."
