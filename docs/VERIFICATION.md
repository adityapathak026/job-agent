# Verification status

**Confirmed** = exercised live from this codebase on the date given. **Suspected** = written
from documented or observed markup but not driven end-to-end. Per the house rule, nothing
Suspected is reported as working; the first supervised run of each flow promotes it here.

Last updated: 2026-12-12 (evening, after the first supervised live run).

## Unit tests

`uv run pytest` — 24 tests: identity/dedupe across 9 URL shapes, deterministic filters,
the submit gate against saved probes (including the résumé-less Flipkart case), LLM JSON
extraction, screening-answer resolution, inbox rule buckets and matching, scoring degradation
(never fabricates). **Confirmed** green 2026-12-12.

## Backend / dashboard

| Item | Status |
|---|---|
| Register → profile PUT → summary → run (preconditions, setup tasks, run report, log) | Confirmed 2026-12-12 via curl against the live server |
| Résumé upload + text extraction (both of Aditya's PDFs, 2.1–2.4k chars) | Confirmed |
| Résumé → profile draft via LLM | Confirmed endpoint; result depends on tier availability |
| Dashboard build + SPA served by FastAPI | Confirmed (`/` returns 200) |
| Scheduler armed at 09:12 Asia/Kolkata | Confirmed in server log; a scheduled firing has not been observed yet |
| Remote browser WebSocket (frames + click/type relay) | Confirmed 2026-12-12: Aditya logged in to LinkedIn and Naukri through it; sessions persisted across fresh launches. The Shine login did not persist (user-side; retry and press Check) |
| Gmail OAuth + triage | Suspected — needs a Google OAuth client (not configured) |
| Invite gate (`INVITE_CODE`): first account exempt, then 403 without/with wrong code, 200 with it; `/api/auth/policy` flips | Confirmed 2026-12-13 against a live server with a throwaway DB and again inside the rebuilt Docker image (dashboard bundle carries the Invite code field); 3 unit tests |
| Docker build + run | Confirmed 2026-12-13: `docker compose build` succeeds after fixing the dashboard copy path; container serves `/` (200) and `/api/auth/register` (200) |

## Browser

| Item | Status |
|---|---|
| Bundled **headless shell** | Confirmed **blocked** by Naukri (Akamai "Access Denied") — do not use |
| Full Chromium (`channel=chromium`) + version-matched non-Headless UA | Confirmed passes Naukri and Shine |

## Discovery (search + extraction)

| Source | Status |
|---|---|
| Naukri | Confirmed 2026-12-12: 20/20 cards with title, company, exp, location, posted, skills, snippet |
| Shine | Confirmed 2026-12-12 after re-deriving selectors for the redesigned `result-card_*` cards: 20/20 with exp/salary/location split correctly |
| LinkedIn | Confirmed 2026-12-12 in Aditya's session: `/jobs/search/` now redirects to the SDUI results page; cards are `[role=button][componentkey^=job-card-component-ref-]`, read positionally. 24/25 Easy Apply cards per query, 69 across five roles. `/jobs/view/<id>/` still shows the Easy Apply button |
| Indeed | Suspected; Cloudflare challenge handling is a HumanTask |
| Wellfound | Suspected; requires login |
| Greenhouse boards API | Confirmed (Stripe: 56 matching roles) |
| Ashby boards API | Confirmed (Notion: 20 matching roles) |
| Lever boards API | Code path confirmed (clean empty results for guessed slugs); no matching company slug tested |

## Scoring / answers (LLM)

| Item | Status |
|---|---|
| Deterministic rejects (salary floor, immediate-joiner, titles, experience) | Confirmed on live Naukri/Shine rows |
| OpenRouter free tier | Confirmed: after the fix (`reasoning.effort=low`, 3k token floor, re-ranked chain) 4 live postings scored in 8 s via `openrouter/free` with correct discipline calls (Java/.NET/Angular-primary rejected, React+TS role 86). Per-model test: aggregator alias + nemotron/muse/flint answer in 1–9 s; gemma endpoints returned provider 429 all day |
| Claude fallback | Not exercised: no Anthropic credentials on this machine (`ant auth login` or `ANTHROPIC_API_KEY`) |

## Apply flows

| Flow | Status |
|---|---|
| Submit gate blocks on dry_run / approve_each / cap / duplicate / PII / captcha / résumé / unfilled | Confirmed by unit tests |
| Ashby application form probe (Notion) | Confirmed 2026-12-12: 16 fields with the real question text for pronoun/EEO/source groups, résumé input `_systemfield_resume`, submit button detected, invisible reCAPTCHA badge correctly not flagged; nothing was typed |
| LinkedIn Easy Apply step walker | Suspected (later steps never driven; see job-hunt portals.md) |
| Naukri one-click + chatbot | **Confirmed 2026-12-12**: 3 supervised approve-each applications (Futurecom, Numinolabs, Smart Energy Water) submitted; chatbot questions (location, notice period, years of React/frontend) answered and `Applied to "…"` confirmation pages captured. Two bugs found and fixed from this run: the confirmation phrase was not recognised (logged `incomplete`), and the years-of-React question was answered with total experience instead of the per-skill figure |
| Shine Apply | Suspected |
| Indeed smartapply | Suspected |
| Wellfound modal | Suspected |
| Greenhouse / Lever / generic form fill + upload | Suspected |
| Workday / SuccessFactors / Taleo / iCIMS | By design: handed off as a manual-apply task |

## How to promote a flow

Run in `dry_run` first (fills everything, gate blocks the submit, screenshots saved as
evidence), then one supervised `approve_each` application per portal, then record the date
and any selector changes here.
