#!/usr/bin/env bash
# Stop and remove the FinAlly container. The data volume is kept.
set -euo pipefail

CONTAINER=finally-app

if ! command -v docker >/dev/null 2>&1; then
  echo "Docker is not installed; nothing to stop."
  exit 0
fi

if docker ps -aq -f "name=^${CONTAINER}$" | grep -q .; then
  docker rm -f "$CONTAINER" >/dev/null
  echo "FinAlly stopped. Data volume 'finally-data' is preserved."
else
  echo "FinAlly is not running."
fi
