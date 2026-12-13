#!/usr/bin/env bash
# One-command self-host: checks Docker, writes .env with generated secrets, starts the stack.
# Usage: ./install.sh            (interactive)   ./install.sh --demo   (also seeds a demo account)
set -euo pipefail
cd "$(dirname "$0")"
say() { printf '\033[1m%s\033[0m\n' "$*"; }

command -v docker >/dev/null 2>&1 || { echo "Docker is required: https://www.docker.com/products/docker-desktop/"; exit 1; }
docker compose version >/dev/null 2>&1 || { echo "Docker Compose v2 is required (ships with Docker Desktop)."; exit 1; }

if [ ! -f .env ]; then
  say "Creating .env"
  cp .env.example .env
  gen() { python3 -c "import secrets;print(secrets.token_urlsafe(48))" 2>/dev/null || openssl rand -base64 48 | tr -d '\n='; }
  fernet() { python3 -c "import base64,os;print(base64.urlsafe_b64encode(os.urandom(32)).decode())" 2>/dev/null || openssl rand -base64 32; }
  sed -i.bak "s|^SECRET_KEY=.*|SECRET_KEY=$(gen)|; s|^ENCRYPTION_KEY=.*|ENCRYPTION_KEY=$(fernet)|" .env && rm -f .env.bak
  printf 'OpenRouter API key (free at https://openrouter.ai/keys; Enter to skip for now): '
  read -r OR_KEY || true
  [ -n "${OR_KEY:-}" ] && sed -i.bak "s|^OPENROUTER_API_KEY=.*|OPENROUTER_API_KEY=$OR_KEY|" .env && rm -f .env.bak
  printf 'Invite code to protect registration (Enter for open registration on localhost): '
  read -r INV || true
  [ -n "${INV:-}" ] && sed -i.bak "s|^INVITE_CODE=.*|INVITE_CODE=$INV|" .env && rm -f .env.bak
else
  say ".env exists; keeping it"
fi

say "Building and starting (first build downloads the browser image, a few minutes)"
docker compose up -d --build
for i in $(seq 1 60); do curl -sf http://localhost:8000/api/health >/dev/null 2>&1 && break; sleep 2; done

if [ "${1:-}" = "--demo" ]; then
  say "Seeding the demo account"
  docker compose exec -T app python -m app.worker.cli seed-demo || true
  echo "Demo login: demo@example.com / demo-demo-1 (dry_run mode: it never submits anything)"
fi

say "Open http://localhost:8000 — the first account you create is the admin."
echo "Next: Profile (upload résumé) → Portals (log in once) → Settings (start in Approve each). See SETUP.md."
