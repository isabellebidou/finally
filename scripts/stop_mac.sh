#!/usr/bin/env bash
# Stop and remove the FinAlly container. The data volume is kept.
set -euo pipefail

if [ -n "$(docker ps -aq --filter 'name=^finally$')" ]; then
  docker rm -f finally >/dev/null
  echo "FinAlly stopped. Data volume 'finally-data' kept."
else
  echo "FinAlly is not running."
fi
