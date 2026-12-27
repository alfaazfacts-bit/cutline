#!/usr/bin/env bash
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"

if [ ! -d "$DIR/frontend/dist" ]; then
  echo "Building Cutline frontend..."
  (cd "$DIR/frontend" && npm install && npm run build)
fi

echo "Starting Cutline on http://localhost:8000"
exec python3 -m uvicorn backend.main:app --host 0.0.0.0 --port 8000
