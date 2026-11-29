#!/usr/bin/env bash
# Build the app image, start a fresh container (throwaway volume, LLM_MOCK=true),
# wait for /api/health, run the Playwright suite, then tear everything down.
# Extra arguments are passed to `playwright test`.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
IMAGE="finally-e2e"
CONTAINER="finally-e2e"
VOLUME="finally-e2e-data-$$"
PORT="${PORT:-8000}"

cleanup() {
  docker rm -f "$CONTAINER" >/dev/null 2>&1 || true
  docker volume rm "$VOLUME" >/dev/null 2>&1 || true
}
trap cleanup EXIT

docker build -t "$IMAGE" "$ROOT"
cleanup
docker run -d --name "$CONTAINER" \
  -v "$VOLUME":/app/db \
  -p "$PORT":8000 \
  -e LLM_MOCK=true \
  -e MASSIVE_API_KEY= \
  "$IMAGE" >/dev/null

echo "Waiting for http://localhost:$PORT/api/health"
for _ in $(seq 1 60); do
  if curl -sf "http://localhost:$PORT/api/health" >/dev/null; then break; fi
  sleep 1
done
curl -sf "http://localhost:$PORT/api/health" >/dev/null || { docker logs "$CONTAINER"; exit 1; }

cd "$ROOT/test"
[ -d node_modules ] || npm ci
status=0
BASE_URL="http://localhost:$PORT" E2E_CONTAINER="$CONTAINER" npx playwright test "$@" || status=$?
if [ "$status" -ne 0 ]; then mkdir -p "$ROOT/test/test-results"; docker logs "$CONTAINER" > "$ROOT/test/test-results/container.log" 2>&1 || true; fi
exit "$status"
