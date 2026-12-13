import { useEffect, useState } from "react";
import { Alert, Box, Button, Checkbox, Chip, FormControlLabel, Grid, MenuItem, Select, Stack, Switch, TextField, Typography } from "@mui/material";
import { api, del, post, put } from "../api";
import { mix, tokens } from "../theme";
import { useApp } from "../components/AppContext";
import { useToast } from "../components/Toast";
import { Dot, PageHeader, Panel, SkeletonRows, sourceLabel } from "../components/ui";
import { Tooltip } from "@mui/material";
import { useThemeMode } from "../components/ThemeMode";
import { ToggleButton, ToggleButtonGroup } from "@mui/material";
import LightModeRoundedIcon from "@mui/icons-material/LightModeRounded";
import DarkModeRoundedIcon from "@mui/icons-material/DarkModeRounded";
import BrightnessAutoRoundedIcon from "@mui/icons-material/BrightnessAutoRounded";

const SECTIONS = [["appearance", "Appearance"], ["autonomy", "Autonomy"], ["resumes", "Résumés"], ["followups", "Follow-ups"], ["safety", "Account safety"], ["notifications", "Notifications"], ["telegram", "Telegram"], ["retention", "Data retention"], ["portals", "Portals"], ["sending", "Sending e-mail"], ["gmail", "Gmail"]];
const WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

export default function Settings() {
  const toast = useToast();
  const { refresh } = useApp();
  const { mode, setMode, resolved } = useThemeMode();
  const [p, setP] = useState<any>(null);
  const [saved, setSaved] = useState<string>("");
  const [portals, setPortals] = useState<any[]>([]);
  const [gmail, setGmail] = useState<any>(null);
  const [mail, setMail] = useState<any>(null);
  const [acct, setAcct] = useState({ host: "smtp.gmail.com", port: 587, username: "", password: "", from_name: "" });
  const [me, setMe] = useState<any>(null);
  const [flags, setFlags] = useState<any>(null);
  const [busy, setBusy] = useState("");
  const [allowSend, setAllowSend] = useState(true);
  const [allowCal, setAllowCal] = useState(true);
  const [preview, setPreview] = useState("");
  const [tg, setTg] = useState<any>(null);
  const [tgLink, setTgLink] = useState<any>(null);
  const [showSmtp, setShowSmtp] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const qs = new URLSearchParams(location.search);
  const load = async () => {
    const prof = (await api("/api/profile")).profile; setP(prof); setSaved(JSON.stringify(prof.submission));
    setGmail(await api("/api/gmail/status")); setMail(await api("/api/email/account")); setPortals(await api("/api/portals")); setTg(await api("/api/telegram/status").catch(() => null));
    const m = await api("/api/auth/me"); setMe(m); if (m.is_admin) setFlags(await api("/api/admin/flags").catch(() => null));
  };
  useEffect(() => {
    load();
    if (qs.get("gmail") === "connected") toast("Gmail connected.");
    if (qs.get("gmail") === "error") toast(`Gmail connection failed: ${qs.get("reason") || "unknown error"}`, "error");
    if (qs.get("gmail")) history.replaceState(null, "", "/settings");
  }, []);
  if (!p) return <Stack spacing={2}><PageHeader title="Settings" /><SkeletonRows rows={4} height={120} /></Stack>;
  const s = p.submission;
  const dirty = JSON.stringify(s) !== saved;
  const setS = (k: string, v: any) => setP({ ...p, submission: { ...s, [k]: v } });
  const save = async () => { setBusy("save"); try { const r = await put("/api/profile", p); setP(r.profile); setSaved(JSON.stringify(r.profile.submission)); toast("Settings saved"); refresh(); } catch (e: any) { toast(e.message, "error"); } finally { setBusy(""); } };
  const saveMail = async () => { setBusy("mail"); try { const r = await post("/api/email/account", acct); toast(`E-mail account verified: ${r.from_addr}`); setAcct({ ...acct, password: "" }); load(); } catch (e: any) { toast(e.message, "error"); } finally { setBusy(""); } };
  const sync = async () => {
    setSyncing(true);
    try {
      const r = await post("/api/gmail/triage");
      const i = r.inbox || {}, ss = r.mail?.sent_sync || {}, f = r.mail?.follow_ups || {};
      toast(r.inbox ? `Mail synced · ${i.mails ?? 0} inbox mails, ${i.updated ?? 0} updated · ${ss.matched ?? 0} of your sent mails matched${ss.new_applications ? `, ${ss.new_applications} new application${ss.new_applications === 1 ? "" : "s"}` : ""} · follow-ups: ${f.sent ?? 0} sent, ${f.awaiting ?? 0} awaiting you${f.replied ? `, ${f.replied} already replied` : ""}` : `Older server build: ${JSON.stringify(r)}`, "info");
      refresh(); load();
    } catch (e: any) { toast(e.message, "error"); } finally { setSyncing(false); }
  };
  const Opt = ({ label, hint }: { label: string; hint: string }) => <Box><Typography variant="body2">{label}</Typography><Typography variant="caption">{hint}</Typography></Box>;

  return (
    <Stack spacing={2.5}>
      <PageHeader title="Settings" subtitle="How autonomous the agent is, where it searches, and how it talks to recruiters." />
      <Grid container spacing={3}>
        <Grid item xs={12} md={2.5} sx={{ display: { xs: "none", md: "block" } }}>
          <Stack spacing={0.25} sx={{ position: "sticky", top: 24 }}>
            {SECTIONS.map(([id, label]) => <Button key={id} size="small" sx={{ justifyContent: "flex-start", color: tokens.ink2 }} onClick={() => document.getElementById(id)?.scrollIntoView({ behavior: "smooth", block: "start" })}>{label}</Button>)}
            {me?.is_admin && <Button size="small" sx={{ justifyContent: "flex-start", color: tokens.rose }} onClick={() => document.getElementById("operator")?.scrollIntoView({ behavior: "smooth" })}>Operator</Button>}
          </Stack>
        </Grid>
        <Grid item xs={12} md={9.5}>
          <Stack spacing={2.5}>
            <Panel id="appearance" title="Appearance" caption="Kept per browser. System follows your operating system and switches with it.">
              <ToggleButtonGroup exclusive value={mode} onChange={(_, v) => v && setMode(v)} size="small">
                <ToggleButton value="light" sx={{ px: 2, gap: 1 }}><LightModeRoundedIcon fontSize="small" /> Light</ToggleButton>
                <ToggleButton value="dark" sx={{ px: 2, gap: 1 }}><DarkModeRoundedIcon fontSize="small" /> Dark</ToggleButton>
                <ToggleButton value="system" sx={{ px: 2, gap: 1 }}><BrightnessAutoRoundedIcon fontSize="small" /> System{mode === "system" ? ` (${resolved})` : ""}</ToggleButton>
              </ToggleButtonGroup>
            </Panel>
            <Panel id="autonomy" title="Autonomy" caption="Hard stops always apply regardless of mode: résumé not attached, a required question with no profile fact, payment or ID fields, captcha, duplicate role, daily cap.">
              <Stack spacing={2}>
                <Select fullWidth value={s.mode} onChange={(e) => setS("mode", e.target.value)} renderValue={(v) => ({ full_auto: "Full auto", approve_each: "Approve each", dry_run: "Dry run" } as any)[v as string]}>
                  <MenuItem value="full_auto"><Opt label="Full auto" hint="Submit forms and send e-mails without asking. Hard stops still block." /></MenuItem>
                  <MenuItem value="approve_each"><Opt label="Approve each" hint="Fill everything, then wait for your approval on Needs you. Recommended to start." /></MenuItem>
                  <MenuItem value="dry_run"><Opt label="Dry run" hint="Discover, score and fill, but never submit or send." /></MenuItem>
                </Select>
                <Grid container spacing={2}>
                  <Grid item xs={6} md={3}><TextField fullWidth type="number" label="Daily application cap" value={s.daily_cap} onChange={(e) => setS("daily_cap", Number(e.target.value))} /></Grid>
                  <Grid item xs={6} md={3}><TextField fullWidth type="number" label="Score threshold (0–100)" value={s.score_threshold} onChange={(e) => setS("score_threshold", Number(e.target.value))} helperText="apply at or above this match" /></Grid>
                  <Grid item xs={12} md={6}>
                    <Select fullWidth value={s.email_applications || "fallback"} onChange={(e) => setS("email_applications", e.target.value)} renderValue={(v) => ({ off: "E-mail recruiters: never", fallback: "E-mail recruiters: only when no form could be submitted", always: "E-mail recruiters: whenever a posting lists an address" } as any)[v as string]}>
                      <MenuItem value="off"><Opt label="Never" hint="Forms only." /></MenuItem>
                      <MenuItem value="fallback"><Opt label="Only when no form could be submitted" hint="The e-mail is a fallback." /></MenuItem>
                      <MenuItem value="always"><Opt label="Whenever a posting lists an address" hint="In addition to the form." /></MenuItem>
                    </Select>
                  </Grid>
                </Grid>
                <FormControlLabel control={<Switch checked={!!s.ats_enabled} onChange={(e) => setS("ats_enabled", e.target.checked)} />} label={<Opt label="Apply on company career pages when a portal redirects there" hint="Greenhouse, Lever, Ashby and own career sites. What it cannot complete becomes a manual task with the link." />} />
              </Stack>
            </Panel>

            <Panel id="resumes" title="Résumés" caption="Several uploaded versions can be routed per posting, and the chosen one re-emphasised for the job. Nothing is ever added that the base résumé does not contain; the side panel shows exactly what moved.">
              <Stack spacing={1}>
                <FormControlLabel control={<Switch checked={s.resume_routing !== false} onChange={(e) => setS("resume_routing", e.target.checked)} />} label={<Opt label="Route to the best uploaded résumé" hint="Uses each résumé's focus keywords (set them on the Profile page)." />} />
                <FormControlLabel control={<Switch checked={s.tailor_resume !== false} onChange={(e) => setS("tailor_resume", e.target.checked)} />} label={<Opt label="Tailor the résumé per posting" hint="Reorders and rewords for the role, renders a PDF, attaches it. Needs a model tier; falls back to the base file." />} />
              </Stack>
            </Panel>

            <Panel id="followups" title="Follow-ups" caption="When a recruiter has not replied, follow up once in the same thread. Needs Gmail connected: the agent checks for a reply first and your own e-mails restart the clock.">
              <Grid container spacing={2} alignItems="center">
                <Grid item xs={12} md={5}><FormControlLabel control={<Switch checked={s.follow_up_enabled !== false} onChange={(e) => setS("follow_up_enabled", e.target.checked)} />} label="Follow up with recruiters who don't reply" /></Grid>
                <Grid item xs={6} md={3}><TextField fullWidth type="number" label="Follow up after (days)" value={s.follow_up_days ?? 2} onChange={(e) => setS("follow_up_days", Number(e.target.value))} disabled={s.follow_up_enabled === false} /></Grid>
                <Grid item xs={6} md={3}><TextField fullWidth type="number" label="Max follow-ups per job" value={s.max_follow_ups ?? 1} onChange={(e) => setS("max_follow_ups", Number(e.target.value))} disabled={s.follow_up_enabled === false} /></Grid>
              </Grid>
            </Panel>

            <Panel id="safety" title="Account safety" caption="Portals forbid automation. The agent paces itself, and with stop-loss on it also pauses a portal the moment it sees warning signs.">
              <FormControlLabel control={<Switch checked={s.stop_loss !== false} onChange={(e) => setS("stop_loss", e.target.checked)} />} label={<Opt label="Stop-loss" hint="Pause a portal on two captchas in a day, three failures in a row, or any 'unusual activity' / 'access denied' page. You resume it from the Portals page." />} />
            </Panel>

            <Panel id="notifications" title="Notifications" caption="Mail to yourself, through the same account that sends recruiter e-mail."
              actions={<><Button size="small" onClick={async () => { try { const r = await api("/api/digest/preview"); setPreview(`${r.subject}\n\n${r.body}`); } catch (e: any) { toast(e.message, "error"); } }}>Preview digest</Button><Button size="small" variant="outlined" onClick={async () => { try { await post("/api/digest/send"); toast("Digest sent to you"); } catch (e: any) { toast(e.message, "error"); } }}>Send now</Button></>}>
              <Stack spacing={1}>
                <FormControlLabel control={<Switch checked={s.notify_email !== false} onChange={(e) => setS("notify_email", e.target.checked)} />} label={<Opt label="E-mail me after a run when something needs me or a conversation moved" hint="One short mail per run, only when there is something to act on." />} />
                <Stack direction="row" spacing={2} alignItems="center" flexWrap="wrap" useFlexGap>
                  <FormControlLabel control={<Switch checked={s.digest_enabled !== false} onChange={(e) => setS("digest_enabled", e.target.checked)} />} label={<Opt label="Weekly digest" hint="Funnel, what went out, who replied, upcoming interviews, what needs you." />} />
                  <Select size="small" value={s.digest_weekday ?? 6} onChange={(e) => setS("digest_weekday", Number(e.target.value))} disabled={s.digest_enabled === false} sx={{ minWidth: 150 }}>
                    {WEEKDAYS.map((d, i) => <MenuItem key={d} value={i}>{d} evening</MenuItem>)}
                  </Select>
                  {preview && <Box sx={{ p: 1.5, bgcolor: tokens.surfaceAlt, border: `1px solid ${tokens.line}`, borderRadius: 2 }}>
                  <Stack direction="row" justifyContent="space-between" alignItems="center"><Typography variant="caption">Digest preview (what Send now would mail you)</Typography><Button size="small" onClick={() => setPreview("")}>Hide</Button></Stack>
                  <Typography component="pre" variant="body2" sx={{ whiteSpace: "pre-wrap", fontFamily: "inherit", m: 0 }}>{preview}</Typography>
                </Box>}
              </Stack>
              </Stack>
            </Panel>

            <Panel id="telegram" title="Telegram" caption="Approvals, questions and logins on your phone, with Approve / Skip buttons and a link straight to the card. One bot serves this server; you link your own chat, and the bot only acts on chats that are linked.">
              {!tg?.configured && <Alert severity="info">The server has no Telegram bot yet. Whoever runs it creates one with @BotFather and sets TELEGRAM_BOT_TOKEN (see SETUP.md); then everyone can connect here.</Alert>}
              {tg?.configured && tg.linked && (
                <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap" useFlexGap>
                  <Dot color={tokens.signal} /><Typography variant="body2">Linked{tg.username ? <> as <b>@{tg.username}</b></> : ""} to <b>@{tg.bot}</b></Typography>
                  <Button size="small" variant="outlined" onClick={async () => { try { const r = await post("/api/telegram/test"); toast(`Test message sent${r.pending_pushed ? `, plus ${r.pending_pushed} pending task(s)` : ""}`); } catch (e: any) { toast(e.message, "error"); } }}>Send test</Button>
                  <Box sx={{ flex: 1 }} />
                  <Button size="small" color="warning" onClick={() => post("/api/telegram/unlink").then(() => { toast("Telegram disconnected"); load(); })}>Disconnect</Button>
                </Stack>
              )}
              {tg?.configured && !tg.linked && (
                <Stack spacing={1.5}>
                  {!tgLink ? (
                    <Box><Button variant="contained" onClick={async () => { try { setTgLink(await post("/api/telegram/link")); } catch (e: any) { toast(e.message, "error"); } }}>Connect Telegram</Button></Box>
                  ) : (
                    <Alert severity="info" action={<Button size="small" onClick={load}>I pressed Start</Button>}>
                      Open <a href={tgLink.url} target="_blank" rel="noreferrer"><b>{tgLink.url}</b></a> on your phone or desktop Telegram and press <b>Start</b>. The code expires in {tgLink.expires_in_minutes} minutes. If the link does not open, send <code>/start {tgLink.code}</code> to @{tgLink.bot}.
                    </Alert>
                  )}
                </Stack>
              )}
              {tg?.configured && (
                <Stack spacing={0.5} sx={{ mt: 1.5 }}>
                  <FormControlLabel control={<Switch checked={s.telegram_tasks !== false} onChange={(e) => setS("telegram_tasks", e.target.checked)} />} label={<Opt label="Push things that need me" hint="Approvals with buttons, questions you can answer by replying, logins and captchas." />} />
                  <FormControlLabel control={<Switch checked={!!s.telegram_run_summary} onChange={(e) => setS("telegram_run_summary", e.target.checked)} />} label={<Opt label="Also a short summary after every run" hint="Off by default to keep the chat quiet." />} />
                </Stack>
              )}
            </Panel>

            <Panel id="retention" title="Data retention" caption="Records are kept for good: the duplicate check and What's working depend on them. Files are the part that grows, and skipped postings can be given a second look.">
              <Grid container spacing={2} alignItems="center">
                <Grid item xs={12} md={4}><TextField fullWidth type="number" label="Delete files of closed applications after (days)" value={s.artifact_retention_days ?? 90} onChange={(e) => setS("artifact_retention_days", Number(e.target.value))} helperText="screenshots, tailored PDFs, run logs · 0 = keep forever" /></Grid>
                <Grid item xs={12} md={4}><TextField fullWidth type="number" label="Re-score skipped postings after (days)" value={s.reconsider_skipped_days ?? 0} onChange={(e) => setS("reconsider_skipped_days", Number(e.target.value))} helperText="only ones skipped on score · 0 = never" /></Grid>
                <Grid item xs={12} md={4}><Typography variant="caption">Both run at the end of each cycle. Re-scoring respects your current threshold and profile; duplicates, already-applied and declined postings are never revisited.</Typography></Grid>
              </Grid>
            </Panel>

            <Panel id="portals" title="Portals to search" caption="Which boards each run searches. Log in on the Portals page; add your own boards there too.">
              <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap>
                {portals.map((pt) => {
                  const on = s.portals.includes(pt.portal);
                  return <Chip key={pt.portal} label={<Stack direction="row" spacing={0.75} alignItems="center"><Dot color={pt.status === "connected" || !pt.needs_login ? tokens.signal : pt.status === "expired" ? tokens.amber : tokens.ink3} /><span>{pt.custom ? pt.label : sourceLabel(pt.portal)}</span></Stack>}
                    onClick={() => setS("portals", on ? s.portals.filter((x: string) => x !== pt.portal) : [...s.portals, pt.portal])} variant={on ? "filled" : "outlined"}
                    sx={{ height: 32, px: 0.5, bgcolor: on ? tokens.inverse : undefined, color: on ? tokens.inverseText : tokens.ink2, "&:hover": { bgcolor: on ? tokens.inverse : tokens.surfaceAlt, opacity: on ? 0.9 : 1 } }} />;
                })}
              </Stack>
            </Panel>

            <Panel id="sending" title="Sending applications by e-mail" caption="When a posting lists a recruiter's address, the agent can e-mail your application with the résumé attached, from your own mailbox.">
              {mail?.via === "gmail" && <Alert severity="success" sx={{ mb: 1.5 }}>Sending as <b>{mail.from_addr}</b> through Gmail. {mail.smtp && "The SMTP account below is a fallback."}</Alert>}
              {mail?.via === "smtp" && <Alert severity="success" sx={{ mb: 1.5 }}>Sending as <b>{mail.from_addr}</b> over SMTP.</Alert>}
              {!mail?.configured && <Alert severity="info" sx={{ mb: 1.5 }}>No sending account yet. Easiest: connect Gmail below with sending allowed.</Alert>}
              {mail?.via === "gmail" && !mail?.smtp && !showSmtp ? (
                <Button size="small" onClick={() => setShowSmtp(true)}>Add an SMTP fallback (optional)</Button>
              ) : mail?.smtp ? (
                <Stack direction="row" spacing={1} alignItems="center">
                  <Typography variant="body2">SMTP <b>{mail.smtp.username}</b> via {mail.smtp.host}:{mail.smtp.port}</Typography>
                  <Button size="small" color="warning" onClick={() => del("/api/email/account").then(() => { toast("SMTP account removed"); load(); })}>Remove</Button>
                </Stack>
              ) : (
                <Grid container spacing={1.5} alignItems="center">
                  <Grid item xs={12} md={3}><TextField fullWidth label="SMTP host" value={acct.host} onChange={(e) => setAcct({ ...acct, host: e.target.value })} /></Grid>
                  <Grid item xs={4} md={1.5}><TextField fullWidth type="number" label="Port" value={acct.port} onChange={(e) => setAcct({ ...acct, port: Number(e.target.value) })} /></Grid>
                  <Grid item xs={8} md={3}><TextField fullWidth label="E-mail address" value={acct.username} onChange={(e) => setAcct({ ...acct, username: e.target.value })} /></Grid>
                  <Grid item xs={6} md={2}><TextField fullWidth type="password" label="App password" value={acct.password} onChange={(e) => setAcct({ ...acct, password: e.target.value })} /></Grid>
                  <Grid item xs={6} md={1.5}><TextField fullWidth label="From name" value={acct.from_name} onChange={(e) => setAcct({ ...acct, from_name: e.target.value })} /></Grid>
                  <Grid item xs={12} md={1}><Button fullWidth variant="contained" disabled={busy === "mail" || !acct.username || !acct.password} onClick={saveMail}>{busy === "mail" ? "…" : "Save"}</Button></Grid>
                  <Grid item xs={12}><Typography variant="caption">Gmail without OAuth: an App Password from myaccount.google.com/apppasswords, host smtp.gmail.com, port 587. The password is encrypted and only used to send.</Typography></Grid>
                </Grid>
              )}
            </Panel>

            <Panel id="gmail" title="Gmail" caption="Reads recruiter mail to move applications forward, recognises e-mails you send to recruiters, and checks for replies before any follow-up. With sending allowed, application e-mails go out from here too. Nothing else is read or sent."
              actions={gmail?.connected && <Button size="small" variant="outlined" disabled={syncing} onClick={sync}>{syncing ? "Syncing…" : "Sync mail now"}</Button>}>
              {!gmail?.configured && <Alert severity="info" sx={{ mb: 1.5 }}>The server has no Google OAuth client configured (GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET). See SETUP.md step 8.</Alert>}
              {gmail?.connected ? (
                <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap" useFlexGap>
                  <Dot color={tokens.signal} /><Typography variant="body2"><b>{gmail.account}</b>{gmail.last_sync && <Typography component="span" variant="caption"> · last sync {new Date(gmail.last_sync).toLocaleString()}</Typography>}</Typography>
                  {gmail.can_send ? <Chip size="small" label="can send" sx={{ bgcolor: tokens.signalSoft, color: tokens.signal }} /> : <Button size="small" onClick={async () => { const r = await post(`/api/gmail/connect?send=true&calendar=${gmail.can_calendar}`); location.href = r.url; }}>Allow sending</Button>}
                  {gmail.can_calendar ? <Chip size="small" label="calendar" sx={{ bgcolor: tokens.signalSoft, color: tokens.signal }} /> : <Tooltip title="Lets the agent put confirmed interview slots on your Google Calendar with reminders"><Button size="small" onClick={async () => { const r = await post(`/api/gmail/connect?send=${gmail.can_send}&calendar=true`); location.href = r.url; }}>Allow calendar</Button></Tooltip>}
                  <Box sx={{ flex: 1 }} />
                  <Button size="small" color="warning" onClick={() => post("/api/gmail/disconnect").then(() => { toast("Gmail disconnected"); load(); })}>Disconnect</Button>
                </Stack>
              ) : (
                <Stack direction="row" spacing={2} alignItems="center" flexWrap="wrap" useFlexGap>
                  <Button variant="contained" disabled={!gmail?.configured} onClick={async () => { const r = await post(`/api/gmail/connect?send=${allowSend}&calendar=${allowCal}`); location.href = r.url; }}>Connect Gmail</Button>
                  <FormControlLabel control={<Checkbox checked={allowSend} onChange={(e) => setAllowSend(e.target.checked)} />} label="also allow sending application e-mails from this Gmail" />
                  <FormControlLabel control={<Checkbox checked={allowCal} onChange={(e) => setAllowCal(e.target.checked)} />} label="and put interview slots on my Google Calendar" />
                </Stack>
              )}
            </Panel>

            {me?.is_admin && (
              <Panel id="operator" title="Operator" caption="You are the admin of this instance." sx={{ borderColor: mix(tokens.rose, 40) }}>
                <FormControlLabel control={<Switch checked={flags?.paused === "1"} color="error" onChange={async (e) => { await post("/api/admin/flags", { key: "paused", value: e.target.checked ? "1" : "0" }); toast(e.target.checked ? "Global kill switch ON: no runs will start for anyone" : "Global kill switch off", e.target.checked ? "warning" : "success"); load(); refresh(); }} />}
                  label={<Opt label="Global kill switch" hint="Stops every user's runs immediately." />} />
              </Panel>
            )}
          </Stack>
        </Grid>
      </Grid>

      <Box sx={{ position: "sticky", bottom: 16, zIndex: 3, display: "flex", justifyContent: "flex-end", pointerEvents: "none" }}>
        <Stack direction="row" spacing={1} alignItems="center" sx={{ pointerEvents: "auto", bgcolor: tokens.inverse, color: tokens.inverseText, borderRadius: 999, pl: 2, pr: 0.75, py: 0.75, boxShadow: "0 12px 32px rgba(21,23,28,.25)", transform: dirty ? "none" : "translateY(80px)", opacity: dirty ? 1 : 0, transition: "all .25s cubic-bezier(.2,.8,.2,1)" }}>
          <Typography variant="body2">Unsaved changes</Typography>
          <Button size="small" sx={{ color: tokens.inverseText }} onClick={() => setP({ ...p, submission: JSON.parse(saved) })}>Discard</Button>
          <Button size="small" variant="contained" disabled={busy === "save"} onClick={save} sx={{ bgcolor: tokens.inverseText, color: tokens.inverse, "&:hover": { bgcolor: tokens.inverseText, opacity: 0.9 } }}>Save</Button>
        </Stack>
      </Box>
    </Stack>
  );
}
