#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"
if [ -z "$ANTHROPIC_API_KEY" ]; then
  echo "warning: ANTHROPIC_API_KEY not set — clip selection will fail"
fi
exec uvicorn backend.app:app --host 127.0.0.1 --port 8000 --reload
