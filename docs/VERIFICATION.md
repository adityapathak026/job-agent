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
| Approve all (`POST /api/tasks/approve-all`): approves form and e-mail reviews, leaves manual hand-offs, optional run start | Confirmed 2026-12-13 against a live server with seeded tasks; 2 unit tests |
| Custom portals CRUD: `{query}` validation, built-in-name clash, auto-added to/removed from `submission.portals` | Confirmed 2026-12-13 via API |
| Custom portal discovery (`GenericPortal.search`: job-link heuristics) and apply (generic form filler) | Suspected — link picker unit-tested on synthetic anchors; no live board driven yet |
| Company-site apply on portal hand-off: follows pop-ups and a second Apply hop; failures become manual tasks with the link | Suspected — code path rewritten, not yet exercised on a live hand-off |
| Submission summary (`Application.submission`: channel, url, confirmation, answers, evidence, verdict) | Confirmed written by `_record` in unit-free review; dashboard renders it; a live applied run has not produced one yet |
| Recruiter e-mail extraction (`core.contacts`) | Confirmed by unit tests (portal/no-reply filtering, dedupe) |
| E-mail applications: SMTP account verify+store (encrypted), policy gate, drafting (model → template fallback), send with résumé, outbound log | Confirmed: account endpoint rejects a bad server; gate + template unit-tested. Suspected: a real SMTP send has not been performed |
| Gmail OAuth sending: optional `gmail.send` scope on connect, stored scopes drive the client, Gmail preferred over SMTP when granted, MIME with résumé attachment | Confirmed 2026-12-13: real consent with both scopes after the PKCE fix, and a real Gmail API send (the Stewart Title follow-up) verified in Sent |
| Follow-ups (`pipeline/followup.py`): due/cap logic, address + subject matching of the user's own sent mail, threaded follow-up message, template | Confirmed by unit tests |
| Follow-ups live: Gmail sent-mail scan, thread reply check (only mail after our last touch counts), follow-up draft queued for approval | Confirmed 2026-12-13 end to end on Aditya's Gmail: a 10-day-old recruiter thread produced a follow-up task; on approval it was sent through the Gmail API and verified in the Sent label as the third message of the original thread with the correct In-Reply-To |
| Recruiter thread → application (`followup.application_from_mail`) | Confirmed 2026-12-13 live: the Stewart Title thread became application #279 (source email, applied 3 Dec, recruiter address captured, Gmail link) |
| Job-alert mining (`inbox/alerts.py`): link unwrapping, portal id canonicalisation, page-title parsing | Confirmed by unit tests; live alert mail not yet processed |
| Schema upgrade of an existing database (`_add_missing_columns`) | Confirmed 2026-12-13 on a copy of the 278-application dev database |
| Dashboard redesign (theme, shell, Overview with live agent feed + stats/activity endpoints, Pipeline table/board + side panel, Tasks, Runs, Portals, Settings, Profile, Login) | Confirmed 2026-12-13: built clean (tsc + vite) and inspected in Chrome against a copy of the dev database at 1440px and emulated iPhone width; every page, the side panel, board view and mobile drawer render with real data. Live-run stage tracking in the agent card is derived from the run log and has not yet been watched during an actual run |
| Theme switch (light / dark / system via CSS-variable tokens) and board drag-and-drop (status change through `POST /api/applications/{id}/status`, any direction for humans with Undo; the agent/inbox path stays one-way) | Confirmed 2026-12-13: dark mode inspected on Overview, Pipeline, panel, Settings, Tasks; a simulated drag from Queue to Applied updated the database copy and showed the toast; manual-backward vs automated-forward-only unit-tested |
| Enhancements 2026-12-13: insights (`core/insights`), similarity/agency dedupe (`core/similarity`), résumé routing (`core/routing`), stop-loss (`core/portal_health`), tailoring guard (`core/tailor.check`), brief fallback, calendar ISO parsing, digest scheduling | Confirmed by unit tests; insights/digest/brief endpoints exercised against the seeded demo database |
| Tailored résumé PDF rendering (Playwright `page.pdf`, no profile) | Confirmed 2026-12-13: sample rendered and read back with pdfplumber |
| Live run #6 (2026-12-13 17:27, approve_each): discovery Naukri 73 + LinkedIn 67; tailored résumés generated for 6 postings by the model (5-6 grounded changes each, 0 unsupported lines); company-site hand-off followed to careers.dazn.com (form reached) and to sapical.com (no form → manual task); approval task created with the tailored PDF; run notification e-mail sent to the user | Confirmed |
| Live: similarity duplicate skip, brief generation, interview slot → Calendar, stop-loss pause, digest send | Suspected — no qualifying event occurred in run #6 |
| Found in run #6 and fixed: alert postings took company from the page <title> (city instead of company for Naukri `/jd/` pages); adapters now read title/company from the page header and correct it again at apply time. Hirist alert links (path-encoded redirects) were not recognised; now unwrapped, and hirist/instahyre/foundit/cutshort/iimjobs/glassdoor postings enter the funnel via the generic filler | Fixed in code; live confirmation pending next run |
| Career-page forms asked for First Name as a human question; the generic filler now answers name/e-mail/phone/notice and learned facts from the profile before asking the model | Fixed in code (unit test); DAZN application re-queued |
| Telegram bot: link codes (expiry, one chat per account), task message formatting per kind with HTML escaping, button callbacks → the same resolve path as the dashboard, long-poll offset persistence | Confirmed by unit tests; live link + button tap pending a bot token on the dev box |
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
