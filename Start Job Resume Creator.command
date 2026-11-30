#!/bin/bash
# Job Resume Creator - created by royal-rao
# Double-click to start, then it opens http://localhost:3100.
# Close this window (or press Ctrl+C) to stop the app.
export PATH="$HOME/.local/node/current/bin:$HOME/.local/bin:$PATH"
ROOT="$(cd "$(dirname "$0")" && pwd)"
URL=http://localhost:3100/dashboard

if curl -sf http://localhost:3100/api/v1/health >/dev/null; then
  echo "Job Resume Creator is already running."
  open "$URL"
  exit 0
fi

cd "$ROOT/apps/backend" && uv run app &
BACK=$!
for i in $(seq 60); do curl -sf http://127.0.0.1:8100/api/v1/health >/dev/null && break; sleep 2; done

cd "$ROOT/apps/frontend" && BACKEND_ORIGIN=http://127.0.0.1:8100 npx next dev --turbopack -H 127.0.0.1 -p 3100 &
FRONT=$!
trap 'kill $BACK $FRONT 2>/dev/null' EXIT INT TERM
for i in $(seq 60); do curl -sf http://localhost:3100 >/dev/null && break; sleep 2; done

open "$URL"
echo
echo "Job Resume Creator is running at http://localhost:3100 - close this window to stop it."
wait
