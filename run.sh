#!/bin/bash
# Local dev launcher (macOS). Secrets are pulled from Keychain by NAME at start-up and
# exported only into this process — nothing is written to disk.
set -euo pipefail
cd "$(dirname "$0")"
export OPENROUTER_API_KEY="${OPENROUTER_API_KEY:-$(security find-generic-password -a openrouter -s openrouter-api-key -w 2>/dev/null || true)}"
export ANTHROPIC_API_KEY="${ANTHROPIC_API_KEY:-$(security find-generic-password -s anthropic-api-key -w 2>/dev/null || true)}"
[ -z "$ANTHROPIC_API_KEY" ] && unset ANTHROPIC_API_KEY   # let the SDK fall back to `ant auth login`
export PYTHONPATH=backend
exec .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" "$@"
