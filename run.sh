#!/bin/bash
# Local dev launcher (macOS). Secrets are pulled from Keychain by NAME at start-up and
# exported only into this process — nothing is written to disk.
set -euo pipefail
cd "$(dirname "$0")"
export OPENROUTER_API_KEY="${OPENROUTER_API_KEY:-$(security find-generic-password -a openrouter -s openrouter-api-key -w 2>/dev/null || true)}"
export ANTHROPIC_API_KEY="${ANTHROPIC_API_KEY:-$(security find-generic-password -s anthropic-api-key -w 2>/dev/null || true)}"
[ -z "$ANTHROPIC_API_KEY" ] && unset ANTHROPIC_API_KEY   # let the SDK fall back to `ant auth login`
# Gmail OAuth client secret (the client ID is not secret and lives in .env).
export GOOGLE_CLIENT_SECRET="${GOOGLE_CLIENT_SECRET:-$(security find-generic-password -a google -s google-oauth-client-secret -w 2>/dev/null || true)}"
[ -z "$GOOGLE_CLIENT_SECRET" ] && unset GOOGLE_CLIENT_SECRET
export PYTHONPATH=backend
exec .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" "$@"
