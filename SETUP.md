# Setup guide — from clone to first application

This runs **on your own computer or server**. Nothing is shared with the author: the database,
your résumé, your portal sessions and your API keys all stay in the `data/` folder and `.env`
file on your machine. A fresh clone has **no users** in it. You create your own account in step 4.

Time needed: about 15 minutes, plus a one-time Docker image download (~2 GB).

> **Before you start — read this once.** LinkedIn, Indeed and Naukri forbid automated applying in
> their terms of service. The agent paces itself (one browser, human-like delays, a daily cap) but
> an account restriction is still possible. Run it only on your own accounts, start in **Dry run**
> mode, and keep the daily cap low.

---

## 1. Install the prerequisites

You need **one** of the two paths below. Docker is simpler. Pick it unless you want to hack on the code.

**Path A — Docker (recommended)**

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (macOS / Windows) or Docker Engine + Compose plugin (Linux).
- Git.

**Path B — run from source**

- Python 3.11 or 3.12, Node.js 20+, Git.
- [`uv`](https://docs.astral.sh/uv/) (fast Python package manager). Install: `curl -LsSf https://astral.sh/uv/install.sh | sh`

## 2. Clone the repo

```bash
git clone https://github.com/adityapathak026/job-agent.git
cd job-agent
```

## 3. Create your `.env` file (keys and secrets)

```bash
cp .env.example .env
```

Open `.env` in any editor and fill these in. Everything else can stay as is.

| Variable | What it is | How to get it |
|---|---|---|
| `SECRET_KEY` | Signs your login sessions | Any long random string. Generate one: `python3 -c "import secrets;print(secrets.token_urlsafe(48))"` |
| `ENCRYPTION_KEY` | Encrypts Gmail tokens at rest | `python3 -c "from cryptography.fernet import Fernet;print(Fernet.generate_key().decode())"` (if that errors, run `pip install cryptography` first, or skip it until you use Gmail) |
| `OPENROUTER_API_KEY` | Free LLM tier for scoring and drafting | Sign up at https://openrouter.ai, then Keys → Create key. Free models need no credit card. |
| `ANTHROPIC_API_KEY` | Optional. Claude as fallback and for unfamiliar application forms | https://console.anthropic.com → API keys. Costs money per use. Leave empty to run on the free tier only. |
| `INVITE_CODE` | Optional. Makes registration invite-only | Any word or phrase you choose. The first account (yours, the admin) never needs it; everyone after does. **Set this before putting the server on the internet.** |
| `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` | Optional. Lets the agent read your Gmail (read-only) to detect rejections and interview invites | See step 8. Skip for now. |

Never commit `.env`. It is already in `.gitignore`.

**macOS without Docker: secrets in Keychain instead of `.env`.** `./run.sh` reads these by name at start-up and exports them only into its own process, so `.env` can leave them blank:

| Secret | Keychain command |
|---|---|
| OpenRouter key | `security add-generic-password -a openrouter -s openrouter-api-key -w 'KEY' -U` |
| Anthropic key (optional) | `security add-generic-password -a anthropic -s anthropic-api-key -w 'KEY' -U` |
| Google OAuth client secret (step 8) | `security add-generic-password -a google -s google-oauth-client-secret -w 'SECRET' -U` |
| Telegram bot token (step 9f) | `security add-generic-password -a telegram -s telegram-bot-token -w 'TOKEN' -U` |

`-U` updates an existing item. To check a value is there without printing it: `security find-generic-password -s google-oauth-client-secret >/dev/null && echo ok`.

## 4. Start the agent

**Path A — Docker**

```bash
docker compose up -d --build
```

The first build downloads the browser image and takes a few minutes. Afterwards:

```bash
docker compose logs -f app      # watch it start; Ctrl-C to stop watching
```

**Path B — from source**

```bash
uv venv --python 3.11 .venv
uv pip install -e ".[dev]"
.venv/bin/python -m playwright install chromium
(cd web && npm install && npm run build)     # builds the dashboard into backend/app/static
PYTHONPATH=backend .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
```

(On macOS, `./run.sh` does the last line and also pulls API keys from Keychain if you store them there.)

Then open **http://localhost:8000** in your browser.

## 5. Create your account (how login works)

The dashboard has its own login, separate from any job portal.

1. On the login page pick the **Create account** tab, enter your name, an email and a password (8+ characters).
2. **The first account created becomes the admin.** The admin can see all users and flip the global pause switch. If you are running this just for yourself, that is you.
3. You are now logged in. Sessions last 7 days, then you log in again with the same email and password.

Other people on the same instance (family, friends) register their own accounts the same way. Each account has its own profile, résumé, portal sessions and application history.

**Keeping strangers out:** set `INVITE_CODE` in `.env` (step 3). The Create account tab then shows an **Invite code** field, and registration is refused without the right code. Your own first account is exempt, so you can set the code before you register. Share the code only with people you want on your server.

## 6. Upload your résumé and fill your profile

Go to **Profile**.

1. Click **Upload PDF / DOCX** and pick your résumé. The agent reads the text and, using the LLM, pre-fills your profile (name, skills, years of experience, current role). On the free tier this can take up to two minutes.
2. Review every pre-filled field and correct what is wrong. **The agent only ever asserts facts from this profile.** If a form asks something the profile does not answer, it stops and asks you instead of guessing.
3. Fill in the screening facts: current CTC, expected CTC, notice period, locations you accept, remote preference, target titles.
4. Click **Save**.

## 7. Log in to the job portals (one-time)

Go to **Portals**. You will see a card for each portal: LinkedIn, Naukri, Shine, Indeed, Wellfound.

1. Click **Log in** on a portal. A live picture of the agent's own browser appears below.
2. Click inside that picture and type exactly as you would on the real site. Your username and password go **directly to the portal**. The agent never sees, stores or logs them. It only keeps the resulting browser session, the same way your own browser stays signed in.
3. Complete any OTP or two-factor step the same way.
4. When the portal shows you as signed in, click **Check** on that card. The chip turns **connected**.
5. Repeat for each portal you want to use. Skip the ones you do not use.

Sessions persist across restarts until the portal expires them. When one expires, the card turns **expired** and a login task appears on **Needs you**.

## 8. (Optional) Connect Gmail for outcome tracking, sending and calendar

Without Gmail the agent still tracks outcomes from each portal's "applied jobs" page. Gmail adds rejections, screening calls and interview invites that arrive by e-mail, lets the agent send recruiter e-mails from your own address (step 9c), recognises e-mails you send to recruiters yourself, and can put confirmed interview slots on your Google Calendar. Reading is read-only; the agent never reads or sends anything unrelated to your applications.

You need a Google OAuth client. It is free and takes about ten minutes.

**8a. Google Cloud Console**

1. Open https://console.cloud.google.com, sign in with the Gmail account you will connect, and create a project (top bar → New Project → name it `job-agent`).
2. **Enable two APIs**: https://console.cloud.google.com/apis/library/gmail.googleapis.com → Enable, and https://console.cloud.google.com/apis/library/calendar-json.googleapis.com → Enable. The second one is only needed for calendar events, but enabling it now saves a round trip later.
3. **Consent screen** (https://console.cloud.google.com/auth/branding): user type **External**, app name `job-agent`, your e-mail for support and developer contact. Leave the app in **Testing**; do not publish.
4. **Test users** (https://console.cloud.google.com/auth/audience): add the Gmail address you will connect. Without this Google answers "Access blocked: job-agent has not completed the Google verification process" (error 403 access_denied).
5. **Scopes** (https://console.cloud.google.com/auth/scopes): Add or remove scopes, then tick `.../auth/gmail.readonly`, `.../auth/gmail.send` and `.../auth/calendar.events`. Save.
6. **Credentials** (https://console.cloud.google.com/apis/credentials): Create credentials → OAuth client ID → **Web application** → name `job-agent local`. Under *Authorised redirect URIs* add exactly:
   ```
   http://localhost:8000/api/gmail/callback
   ```
   Replace host and port if you run elsewhere; it must match `BASE_URL` in `.env`. Create, then copy the **Client ID** and **Client secret**.

**8b. Store the two values**

The client ID is not secret and goes in `.env`:
```
GOOGLE_CLIENT_ID=1234567890-abcdefg.apps.googleusercontent.com
```
Paste it once; a common slip is ending up with `.apps.googleusercontent.com` twice.

The client secret:
- **Docker**: put it in `.env` as `GOOGLE_CLIENT_SECRET=…` (the container cannot read a Keychain).
- **macOS with `./run.sh`**: keep it out of files and in Keychain. `run.sh` reads it by name at start-up:
  ```
  security add-generic-password -a google -s google-oauth-client-secret -w 'PASTE_CLIENT_SECRET' -U
  ```
  and leave `GOOGLE_CLIENT_SECRET=` empty in `.env`.

Restart the agent after either.

**8c. Connect**

1. Settings → Gmail. The blue "no Google OAuth client" notice is gone. Keep **also allow sending** and **put interview slots on my Google Calendar** ticked as you like, press **Connect Gmail**.
2. Google warns "Google hasn't verified this app": Advanced → *Go to job-agent (unsafe)*. That is expected for a Testing app that only you use.
3. Tick the permissions and Continue. Settings shows your address with chips **can send** and **calendar** for the scopes you granted. You can add a missing scope later with **Allow sending** or **Allow calendar** on the same card.

**If it fails**

| Message | Cause |
|---|---|
| Access blocked / 403 access_denied | Your address is not a test user (8a step 4) |
| redirect_uri_mismatch | The redirect URI in the client is not exactly `BASE_URL/api/gmail/callback` |
| invalid_scope | The API is not enabled or the scope is not on the consent screen (8a steps 2 and 5) |
| Gmail connection failed: … on Settings | The server shows the exact reason; the common one is a wrong client ID or secret |

## 9. Choose how cautious the agent should be

Go to **Settings**.

| Mode | What happens |
|---|---|
| **Dry run** (start here) | Searches, scores, fills forms, but never clicks submit. Review what it would have done under **Pipeline**. |
| **Approve each** | Fills each application, then waits for your approval on **Needs you** before submitting. |
| **Full auto** | Submits on its own. Hard stops below still apply. |

Also set the **daily application cap** (default 8) and the **score threshold** (default 60 out of 100; lower means it applies to more roles).

**Hard stops that always block a submit**, in any mode: résumé not attached · a required question with no profile fact · payment, Aadhaar, PAN, bank or password fields · captcha · same role at the same company already applied · daily cap reached.

## 9b. Add your own job boards (optional)

Built-in portals are LinkedIn, Naukri, Shine, Indeed and Wellfound. To add another board:

1. On the board's website, search for one of your target roles and copy the address of the results page.
2. In it, replace your search term with `{query}` (and the location, if present, with `{location}`).
   Example: `https://www.foundit.in/srp/results?query={query}&locations={location}`
3. Go to **Portals → Add a portal**, give it a name, paste the address, add the login page address if the board needs an account, and click **Add**.
4. If it needs login, click **Log in** on its card and sign in through the remote browser as in step 7.

The agent reads job links from that results page for each of your target roles and applies through the board's own form. Boards it has never seen are **Suspected** until you have watched one run: keep them in Dry run or Approve-each first.

## 9c. Let the agent e-mail recruiters (optional)

Some postings say "send your CV to name@company.com". The agent can do that for you, from your own mailbox, with your résumé attached.

1. **Pick a mailbox.** Easiest: connect Gmail in **Settings → Gmail** with **also allow sending** ticked (or click **Allow sending** if Gmail is already connected read-only). No password is ever stored; Google's consent screen grants only read and send. Alternative for any provider: **Settings → Sending applications by e-mail**, enter the SMTP host, port, address and an App Password (Gmail: `smtp.gmail.com`, `587`, App Password from myaccount.google.com/apppasswords). The agent logs in once to verify before saving; the password is stored encrypted. When both exist, Gmail OAuth is used and SMTP is the fallback.
2. **Settings → Autonomy → E-mail recruiters.** Choose when to send:
   - *only when no form could be submitted* (default) — the e-mail is a fallback.
   - *whenever a posting lists an address* — in addition to the form.
   - *never*.
3. E-mails follow your mode: **Dry run** only drafts, **Approve each** shows you the full e-mail on Needs you before sending, **Full auto** sends. The same address is never e-mailed twice for the same role, and no-reply or portal addresses are never used.

Every draft and send is kept in the application's **Submission summary** (Pipeline → click a row).

## 9d. Follow-ups and your own recruiter e-mails

With Gmail connected, the agent also:

- **Recognises e-mails you send yourself.** Any mail from your Gmail to a recruiter address found in a posting, or whose subject names the company and role, is logged against that application as "your own e-mail". The application counts as applied, any draft the agent was holding for that recruiter is dropped, and the follow-up timer restarts.
- **Follows up when nobody replies.** Settings → Autonomy: *Follow up after (days)*, default 2, and *Max follow-ups per job*, default 1. Change them whenever you like; the next sync uses the new values. A follow-up goes out only if Gmail shows no reply from that recruiter, in the original thread, without re-attaching the résumé. It follows your mode: Dry run drafts, Approve each shows it on Needs you, Full auto sends.
- Covers three cases: applications the agent e-mailed, applications you e-mailed yourself, and portal applications where the posting listed a recruiter address even though the form was submitted.

- **Turns recruiter threads into applications.** If a recruiter mailed you a job description and you replied from Gmail, that thread becomes an application on its own (company and title read from the subject, or extracted by the model when the subject is vague), with a link back to the mail. It is then followed up like any other.
- **Mines job-alert mails.** LinkedIn, Naukri, Shine, Indeed and Wellfound alert digests are not something to answer. Every job link in them is pulled into discovery on the next run, read on its portal, scored and applied like a search result. They never appear under "needs your reply".

Both run at the end of every daily cycle and whenever you click **Sync mail now** on the Settings page (alert mining runs during the cycle, since it needs the browser). Without Gmail connected none of this happens, and the run log says so. Mail that does need your reply is listed on the Dashboard with an **Open in Gmail** button.

## 9e. Résumés, interview prep, insights and safety (all on by default)

- **Several résumés.** Upload more than one on Profile and give each a *Strongest for* line (e.g. `react, typescript, frontend`). The agent picks the best version per posting and says why in the application's panel.
- **Tailoring.** The chosen résumé is re-emphasised for the posting and rendered to a PDF: bullets reordered, wording aligned to the job's vocabulary, nothing added. Every line the model returns is checked against your original; unsupported lines are dropped and counted. The panel shows the changes and lets you open the PDF. Turn it off under Settings → Résumés if you prefer the file as uploaded.
- **Duplicates and agencies.** The same job seen through another portal or a staffing agency is skipped with a note pointing at the original, so one job is never applied to twice. Agency posters get an "agency" tag.
- **Interview brief.** When an application reaches Screening or Interviewing, a one-page brief is prepared from the posting and the thread: likely questions, your matching facts, gaps, questions to ask. Open the card to read it or press Prepare.
- **Calendar.** Tick *put interview slots on my Google Calendar* when connecting Gmail (or press Allow calendar later). Confirmed slots in interview mails become events with reminders; without the scope they still appear under Upcoming interviews.
- **What's working.** After about ten submitted applications the Overview shows reply rates by score band, source and title word, and suggests a threshold when the data supports one. One click applies it.
- **Stop-loss.** Two captchas in a day, three failures in a row, or an "unusual activity" / "access denied" page pauses that portal and tells you. Check the account in your own browser, then press Resume on Portals.
- **Notifications.** A short e-mail after any run that needs you or moved a conversation, and a weekly digest on the evening you choose (Settings → Notifications, with Preview and Send now).

## 9f. Telegram: approve from your phone (optional)

One bot per server; every user links their own chat.

**Once, by whoever runs the server:**
1. In Telegram open **@BotFather**, send `/newbot`, pick a name and a username ending in `bot`. Copy the token.
2. Put it in `.env` as `TELEGRAM_BOT_TOKEN=…` (Docker) or, on a Mac using `run.sh`, store it in Keychain:
   `security add-generic-password -a telegram -s telegram-bot-token -w 'PASTE_TOKEN' -U`
3. Restart. The server starts long-polling the bot; no public URL or webhook is needed.

**Each user:** Settings → Telegram → **Connect Telegram**, open the link it shows (or send `/start <code>` to the bot) and press Start. The code expires in 15 minutes and binds that chat to that account only; a chat can belong to one account at a time.

From then on, after every run and every mail sync, anything that needs you arrives in the chat: approvals with **Approve / Skip** (or **Send e-mail / Skip** for drafts), questions you answer by replying to the message, logins and captchas with a **Done** button, each with a link that opens the exact card in the dashboard. Actions from the chat are recorded on the application's timeline as "from Telegram". An optional one-line run summary can be switched on in the same section.

## 9f-bis. Data retention

Records are kept for good: the duplicate check and the What's working panel need them. Files are the part that grows. **Settings → Data retention** has two numbers:

- *Delete files of closed applications after N days* (default 90): screenshots, tailored PDFs and run logs of skipped, expired and rejected applications are removed; the records and their timelines stay. 0 keeps everything.
- *Re-score skipped postings after N days* (default 0 = never): postings that were skipped only because of their score are put back for scoring against your current profile and threshold. Duplicates, already-applied and declined postings are never revisited.

Both run at the end of every cycle.

## 10. Run it

- **Right now:** on the **Dashboard** click **Run now**. Watch progress on **Runs**.
- **Every day:** nothing to do. A cycle runs automatically at **09:12 local time** (change `CYCLE_HOUR_LOCAL` / `CYCLE_MINUTE_LOCAL` in `.env`). Keep the computer or server on at that time.

Each cycle: discover new roles on your connected portals → score them against your profile → apply to the ones above threshold, up to your cap → log everything under **Pipeline** → read portal pages and Gmail for outcomes.

## 11. Check "Needs you" regularly

Anything the agent refused to guess becomes a task here. When several approvals pile up, **Approve all** approves every pending form and e-mail in one click; **Approve all & run now** also starts a run so the approved forms go out immediately. Manual-apply hand-offs are never bulk-approved: those need you.

- **Question** — a form asked something not in your profile. Type the answer once. It is saved to your profile and reused forever.
- **Login / captcha** — a portal session expired or showed a captcha. Click through to the remote browser and handle it.
- **Approval** — in Approve-each mode, review the filled form (or the drafted e-mail) and approve or reject.
- **Manual apply** — a portal sent the agent to a company site whose form it could not complete (for example Workday, which demands its own account, or a form inside an iframe). The task holds the exact link; click **I applied** once you have done it so the record stays correct.

## 11b. Check what was actually submitted

**Pipeline** has a table and a board view (toggle top right). On the board you can drag a card into another column to set its status by hand, for example when a recruiter called you directly. Every move shows an Undo for a few seconds, and you can drag in any direction; only the agent's own automatic updates are one-way. Light, dark or system theme is under **Settings → Appearance** or the moon/sun button at the bottom of the sidebar.

Open **Pipeline**, filter by **applied**, and click a row. The **Submission summary** shows where it went (portal, company career page or e-mail), when, which résumé, every answer typed into the form, the confirmation sentence the page showed, and the before/after screenshots. A **confirmed** chip means the page itself acknowledged the submission; **unconfirmed** means submit was clicked but no acknowledgement text was seen, so check the screenshot and the portal's applied list.

## 12. Pausing and stopping

- **Pause just yourself:** Dashboard → the **Agent active** switch.
- **Pause everyone (admin):** Settings → **Operator** → **Global kill switch**, or from a terminal:
  ```bash
  # Docker
  docker compose exec app python -m app.worker.cli pause
  # from source
  PYTHONPATH=backend .venv/bin/python -m app.worker.cli pause
  ```
- **Stop the service:** `docker compose down` (data is kept in the `job-agent-data` volume) or Ctrl-C the uvicorn process.

## 13. Keeping it running on a server (optional)

For a cycle that runs even when your laptop is closed, use a small VPS (2 vCPU, 4 GB RAM minimum; Chromium is memory-hungry).

1. Install Docker on the server, clone the repo, create `.env` as in step 3.
2. Set `BASE_URL=https://your-domain.example` in `.env` and use the same host in the Gmail redirect URI.
3. Put a reverse proxy with HTTPS in front of port 8000, e.g. [Caddy](https://caddyserver.com): a two-line `Caddyfile` of `your-domain.example { reverse_proxy localhost:8000 }` gets you automatic TLS.
4. `docker compose up -d --build`.
5. Make sure `INVITE_CODE` is set in `.env` **before** starting, then register your account immediately so you hold the admin seat. Anyone else needs the invite code to register. A firewall or VPN in front is still a good idea.

## Troubleshooting

| Symptom | Fix |
|---|---|
| Naukri shows "Access Denied" | You are running the headless-shell browser. Keep `BROWSER_CHANNEL=chromium` (the default) and make sure `playwright install chromium` ran. |
| Résumé uploaded but profile not pre-filled | No LLM tier answered. Check `OPENROUTER_API_KEY`, or run `python -m app.worker.cli llm` to see which tiers are live. Fill the profile by hand meanwhile. |
| Portal card stays "not connected" after login | Click **Check** again after the page fully loads. If it still fails, the portal may have logged you out; log in again. |
| Docker: Chromium crashes | `shm_size: "1gb"` is set in `docker-compose.yml`; do not remove it. Give Docker Desktop at least 4 GB RAM. |
| Scheduled run did not happen | The machine was asleep or the container was down at 09:12. Use **Run now** or move it to a server (step 13). |
| Jobs found but nothing applied | Expected in Dry run. Also check score threshold, daily cap, and **Needs you** for blocked submits. |

## Where your data lives

| Path | Contents |
|---|---|
| `.env` | Your keys. Never shared, never committed. |
| `data/job-agent.db` (or the Docker volume `job-agent-data`) | Users, profiles, applications, tasks. |
| `data/users/<id>/` | Your résumé files and the portal browser profile (cookies and sessions). |

Delete these two and you are back to a fresh install.

## What has actually been tested

See `docs/VERIFICATION.md`. In short: discovery on LinkedIn, Naukri and Shine, LinkedIn Easy Apply up to the submit gate, and the remote-browser login flow are confirmed live. Indeed, Wellfound and company career-page (Greenhouse / Lever / Ashby) apply flows are written from their documented markup but have not yet been driven end to end. Start those in Dry run or Approve-each mode.
