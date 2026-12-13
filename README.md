# job-agent

An autonomous job-application agent for anyone: upload a résumé, answer a short intake, log in to
your portals once, and it discovers matching roles every day, scores them for fit, applies, and
tracks each application through to its outcome — without a human in the loop, except where it
refuses to guess.

**Sources:** LinkedIn (Easy Apply), Naukri, Shine, Indeed, Wellfound, plus company career pages on
Greenhouse, Lever and Ashby (Workday and other account-gated ATSs are handed to you with a link).

**Outcomes:** Gmail (read-only OAuth) is classified into rejection / screening / interview / offer and
matched to your applications; portal "applied jobs" pages are read too.

**Also:** add any job board yourself (a search URL with `{query}`); when a portal redirects to a
company's own career page the agent applies there, and hands you the exact link if it cannot; every
submission keeps an auditable summary (where, when, what was answered, confirmation text, before/after
screenshots); and when a posting lists a recruiter's e-mail address the agent can send your application
from **your own mailbox** with the résumé attached, logging every draft and send. It follows up in the
same thread when a recruiter has not replied after a configurable number of days, recognises e-mails you
sent to recruiters yourself, and approvals can be granted one by one or all at once.

**And:** routes between your uploaded résumés and tailors the chosen one per posting (re-emphasis only, every
line checked against the original); detects the same job reposted by agencies or other portals; prepares an
interview brief when a conversation starts and puts confirmed slots on your Google Calendar; shows which score
bands, sources and title words actually convert for you and suggests a threshold; pauses a portal on captcha
bursts or "unusual activity" pages (stop-loss); and mails you a weekly digest plus a short note after any run
that needs you. Light and dark themes.

## Safety model

The agent asserts only facts from your profile. Everything below is enforced in code
(`backend/app/core/preflight.py`), not prose, and blocks the submit click:

- résumé not confirmed attached · a required question with no profile fact · payment / Aadhaar /
  PAN / bank / password fields · captcha · duplicate role at the same company · daily cap ·
  `dry_run` / un-approved `approve_each` mode · LinkedIn's empty-modal stall.

Anything blocked becomes a task on the **Needs you** page: a question (your answer is saved and
reused forever), a login/OTP (driven through the remote browser), or an approval. Kill switches:
per user (dashboard toggle) and global (admin flag or `python -m app.worker.cli pause`).

> LinkedIn, Indeed and Naukri prohibit automated applying in their terms. The agent paces itself
> (one browser at a time, jittered delays, daily caps) but cannot remove the risk of an account
> restriction. Each user must accept this at onboarding.

## What it looks like

![Overview](docs/screenshots/overview.png)
![Pipeline board](docs/screenshots/board.png)
![Application panel](docs/screenshots/panel.png)

(Screenshots are from the seeded demo account: `python -m app.worker.cli seed-demo`, or `./install.sh --demo`.)

## Setup

Fastest: `./install.sh` (Docker required) writes `.env` with generated secrets, asks for an OpenRouter key and
optional invite code, and starts the stack. `./install.sh --demo` also seeds a demo account in dry-run mode.


New here? Follow **[SETUP.md](SETUP.md)** — every step from clone to first application, including
how accounts and portal logins work. The short version is below.

## Run locally (dev)

```bash
uv venv --python 3.11 .venv
uv pip install -e ".[dev]"
.venv/bin/python -m playwright install chromium
(cd web && npm install && npm run build)          # dashboard -> backend/app/static
cp .env.example .env                              # set SECRET_KEY, ENCRYPTION_KEY
./run.sh                                          # macOS: pulls keys from Keychain; elsewhere run uvicorn directly
```

Open http://localhost:8000 — the first account created is the admin. Set `INVITE_CODE` in `.env` before
exposing the server to the internet; registration is then refused without it (the first account is exempt).

## Run with Docker

```bash
cp .env.example .env   # fill in keys
docker compose up -d --build
```

## LLM tiers

1. **OpenRouter free models** — discovered at runtime (the free roster churns), used for bulk
   scoring, drafting, mail classification.
2. **Claude** (`ANTHROPIC_MODEL`, default `claude-opus-5-5`) — fallback, and first choice for
   mapping unfamiliar ATS forms (with a screenshot). Credentials: `ANTHROPIC_API_KEY` or
   `ant auth login`.

If no tier can answer, a posting is left *unscored* and a question becomes a human task. The
agent never fabricates a score or an answer.

## Operator CLI

```bash
PYTHONPATH=backend .venv/bin/python -m app.worker.cli users
PYTHONPATH=backend .venv/bin/python -m app.worker.cli run 1 --max-applications 3
PYTHONPATH=backend .venv/bin/python -m app.worker.cli pause          # global kill switch on
PYTHONPATH=backend .venv/bin/python -m app.worker.cli llm            # which tiers are live
```

## Layout

```
backend/app/core       profile schema · identity/dedupe · filters · scoring · answers · preflight gate
backend/app/llm        openrouter (tier 1) · anthropic (tier 2) · router · prompts
backend/app/browser    per-user persistent Chromium · pacing · remote-control relay
backend/app/portals    linkedin naukri shine indeed wellfound · ats/{boards,detect,generic_form}
backend/app/pipeline   cycle (discover→score→apply→log→track→report) · track
backend/app/inbox      gmail oauth/client · classify · match
backend/app/api        auth · profile/resumes · portals/remote ws · runs/applications/tasks · gmail
backend/app/worker     APScheduler daily cycles · operator CLI
web/                   React + TS + MUI dashboard
```

## Verification status

See `docs/VERIFICATION.md` for what has actually been exercised live versus written from
documented markup (Confirmed vs Suspected).

## License

MIT — see `LICENSE`. Use it on your own accounts; the portal terms-of-service risk described above is yours.
