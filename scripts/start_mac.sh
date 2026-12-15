#!/usr/bin/env bash
# Build (if needed) and start the FinAlly container. Safe to run repeatedly.
set -euo pipefail

IMAGE=finally
CONTAINER=finally-app
VOLUME=finally-data
PORT=8000
URL="http://localhost:${PORT}"

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

BUILD=false
OPEN_BROWSER=true
for arg in "$@"; do
  case "$arg" in
    --build) BUILD=true ;;
    --no-browser) OPEN_BROWSER=false ;;
    *) echo "Unknown option: $arg" >&2; exit 1 ;;
  esac
done

if ! command -v docker >/dev/null 2>&1; then
  echo "Docker is required. Install Docker Desktop and try again." >&2
  exit 1
fi

if [ ! -f .env ]; then
  cp .env.example .env
  echo "Created .env from .env.example. Add your OPENROUTER_API_KEY to .env and rerun."
  exit 1
fi

if [ "$BUILD" = true ] || ! docker image inspect "$IMAGE" >/dev/null 2>&1; then
  docker build -t "$IMAGE" .
fi

if docker ps -q -f "name=^${CONTAINER}$" | grep -q .; then
  echo "FinAlly is already running."
elif docker ps -aq -f "name=^${CONTAINER}$" | grep -q .; then
  docker start "$CONTAINER" >/dev/null
else
  docker run -d --name "$CONTAINER" -p "${PORT}:8000" \
    -v "${VOLUME}:/app/db" --env-file .env "$IMAGE" >/dev/null
fi

echo "FinAlly is running at ${URL}"

if [ "$OPEN_BROWSER" = true ]; then
  if command -v open >/dev/null 2>&1; then open "$URL"
  elif command -v xdg-open >/dev/null 2>&1; then xdg-open "$URL" >/dev/null 2>&1 || true
  fi
fi
