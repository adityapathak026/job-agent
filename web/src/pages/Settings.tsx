import { useEffect, useState } from "react";
import { Alert, Button, Card, CardContent, Checkbox, Chip, FormControlLabel, Grid, LinearProgress, MenuItem, Select, Stack, TextField, Typography } from "@mui/material";
import { api, del, post, put } from "../api";

export default function Settings() {
  const [p, setP] = useState<any>(null);
  const [portals, setPortals] = useState<any[]>([]);
  const [gmail, setGmail] = useState<any>(null);
  const [mail, setMail] = useState<any>(null);
  const [acct, setAcct] = useState({ host: "smtp.gmail.com", port: 587, username: "", password: "", from_name: "" });
  const [me, setMe] = useState<any>(null);
  const [flags, setFlags] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [allowSend, setAllowSend] = useState(true);
  const [showSmtp, setShowSmtp] = useState(false);
  const qs = new URLSearchParams(location.search);
  const [msg, setMsg] = useState(qs.get("gmail") === "connected" ? "Gmail connected." : qs.get("gmail") === "error" ? `Gmail connection failed: ${qs.get("reason") || "unknown error"}` : "");
  const load = async () => {
    setP((await api("/api/profile")).profile); setGmail(await api("/api/gmail/status")); setMail(await api("/api/email/account"));
    setPortals(await api("/api/portals")); const m = await api("/api/auth/me"); setMe(m);
    if (m.is_admin) setFlags(await api("/api/admin/flags").catch(() => null));
  };
  useEffect(() => { load(); }, []);
  if (!p) return <LinearProgress />;
  const s = p.submission;
  const setS = (k: string, v: any) => setP({ ...p, submission: { ...s, [k]: v } });
  const save = async () => { try { await put("/api/profile", p); setMsg("Saved."); } catch (e: any) { setMsg(e.message); } };
  const saveMail = async () => {
    setBusy(true); setMsg("");
    try { const r = await post("/api/email/account", acct); setMsg(`E-mail account verified and saved: ${r.from_addr}`); setAcct({ ...acct, password: "" }); load(); }
    catch (e: any) { setMsg(e.message); }
    setBusy(false);
  };

  return (
    <Stack spacing={2}>
      <Typography variant="h5" fontWeight={700}>Settings</Typography>
      {msg && <Alert severity="info" onClose={() => setMsg("")}>{msg}</Alert>}
      <Card variant="outlined"><CardContent>
        <Typography variant="h6" gutterBottom>Autonomy</Typography>
        <Grid container spacing={2} alignItems="center">
          <Grid item xs={12} md={4}>
            <Select fullWidth size="small" value={s.mode} onChange={(e) => setS("mode", e.target.value)}>
              <MenuItem value="full_auto">Full auto — submit without asking (hard stops still enforced)</MenuItem>
              <MenuItem value="approve_each">Approve each — fill, then wait for my approval</MenuItem>
              <MenuItem value="dry_run">Dry run — do everything except submit</MenuItem>
            </Select>
          </Grid>
          <Grid item xs={6} md={2}><TextField fullWidth size="small" type="number" label="Daily application cap" value={s.daily_cap} onChange={(e) => setS("daily_cap", Number(e.target.value))} /></Grid>
          <Grid item xs={6} md={2}><TextField fullWidth size="small" type="number" label="Score threshold (0-100)" value={s.score_threshold} onChange={(e) => setS("score_threshold", Number(e.target.value))} /></Grid>
          <Grid item xs={12} md={4}>
            <Select fullWidth size="small" value={s.email_applications || "fallback"} onChange={(e) => setS("email_applications", e.target.value)}>
              <MenuItem value="off">E-mail recruiters: never</MenuItem>
              <MenuItem value="fallback">E-mail recruiters: only when no form could be submitted</MenuItem>
              <MenuItem value="always">E-mail recruiters: whenever a posting lists an address</MenuItem>
            </Select>
          </Grid>
          <Grid item xs={12} md={3}>
            <FormControlLabel control={<Checkbox checked={s.follow_up_enabled !== false} onChange={(e) => setS("follow_up_enabled", e.target.checked)} />} label="Follow up with recruiters who don't reply" />
          </Grid>
          <Grid item xs={6} md={2}><TextField fullWidth size="small" type="number" label="Follow up after (days)" value={s.follow_up_days ?? 2} onChange={(e) => setS("follow_up_days", Number(e.target.value))} disabled={s.follow_up_enabled === false} /></Grid>
          <Grid item xs={6} md={2}><TextField fullWidth size="small" type="number" label="Max follow-ups per job" value={s.max_follow_ups ?? 1} onChange={(e) => setS("max_follow_ups", Number(e.target.value))} disabled={s.follow_up_enabled === false} /></Grid>
          <Grid item xs={12} md={5}><Typography variant="caption" color="text.secondary">Applies to applications you e-mailed, ones the agent e-mailed, and portal applications where the posting listed a recruiter address. Needs Gmail connected: the agent checks for a reply first and never follows up on a thread that has one. Your own e-mails to a recruiter restart the clock.</Typography></Grid>
          <Grid item xs={12}>
            <Typography variant="subtitle2">Portals to search</Typography>
            {portals.map((pt) => <FormControlLabel key={pt.portal} control={<Checkbox checked={s.portals.includes(pt.portal)} onChange={(e) => setS("portals", e.target.checked ? [...s.portals, pt.portal] : s.portals.filter((x: string) => x !== pt.portal))} />} label={pt.custom ? `${pt.label} (custom)` : pt.portal} />)}
            <FormControlLabel control={<Checkbox checked={!!s.ats_enabled} onChange={(e) => setS("ats_enabled", e.target.checked)} />} label="Also apply on company career pages when a portal redirects there (Greenhouse, Lever, Ashby, own career sites…)" />
          </Grid>
        </Grid>
        <Typography variant="caption" color="text.secondary">Hard stops that always block a submit regardless of mode: résumé not attached, a required question with no profile fact, payment or ID-document fields, captcha, duplicate role, daily cap. E-mails follow the same mode: none in Dry run, each one shown to you in Approve each.</Typography>
        <Stack direction="row" sx={{ mt: 2 }}><Button variant="contained" onClick={save}>Save</Button></Stack>
      </CardContent></Card>

      <Card variant="outlined"><CardContent>
        <Typography variant="h6" gutterBottom>Sending applications by e-mail</Typography>
        <Typography variant="body2" color="text.secondary" gutterBottom>
          When a posting lists a recruiter's address, the agent can e-mail your application with the résumé attached, from <b>your own mailbox</b>.
          Easiest: connect Gmail below with sending allowed. Otherwise add any mailbox by SMTP (for Gmail without OAuth: an App Password from myaccount.google.com/apppasswords, smtp.gmail.com, port 587). SMTP passwords are encrypted on this server and only used to send.
        </Typography>
        {mail?.via === "gmail" && <Alert severity="success" sx={{ mb: 1 }}>Sending as <b>{mail.from_addr}</b> through Gmail (OAuth). {mail.smtp && "The SMTP account below is kept as a fallback."}</Alert>}
        {mail?.via === "gmail" && !mail?.smtp && !showSmtp ? (
          <Button size="small" onClick={() => setShowSmtp(true)}>Add an SMTP fallback (optional)</Button>
        ) : mail?.smtp ? (
          <Stack direction="row" spacing={1} alignItems="center">
            <Typography variant="body2">SMTP account <b>{mail.smtp.username}</b> via {mail.smtp.host}:{mail.smtp.port}{mail.via === "smtp" && " — active"}</Typography>
            <Button size="small" color="warning" onClick={() => del("/api/email/account").then(load)}>Remove</Button>
          </Stack>
        ) : (
          <Grid container spacing={1} alignItems="center">
            <Grid item xs={12} md={3}><TextField fullWidth size="small" label="SMTP host" value={acct.host} onChange={(e) => setAcct({ ...acct, host: e.target.value })} /></Grid>
            <Grid item xs={4} md={1}><TextField fullWidth size="small" type="number" label="Port" value={acct.port} onChange={(e) => setAcct({ ...acct, port: Number(e.target.value) })} /></Grid>
            <Grid item xs={8} md={3}><TextField fullWidth size="small" label="E-mail address (username)" value={acct.username} onChange={(e) => setAcct({ ...acct, username: e.target.value })} /></Grid>
            <Grid item xs={6} md={2}><TextField fullWidth size="small" type="password" label="App password" value={acct.password} onChange={(e) => setAcct({ ...acct, password: e.target.value })} /></Grid>
            <Grid item xs={6} md={2}><TextField fullWidth size="small" label="Your name (From)" value={acct.from_name} onChange={(e) => setAcct({ ...acct, from_name: e.target.value })} /></Grid>
            <Grid item xs={12} md={1}><Button fullWidth variant="contained" disabled={busy || !acct.username || !acct.password} onClick={saveMail}>{busy ? "Testing…" : "Save"}</Button></Grid>
          </Grid>
        )}
      </CardContent></Card>

      <Card variant="outlined"><CardContent>
        <Typography variant="h6" gutterBottom>Gmail</Typography>
        <Typography variant="body2" color="text.secondary" gutterBottom>Reads recruiter mail (rejection, interview, offer…) to move your applications forward, recognises e-mails you send to recruiters yourself, and checks for replies before any follow-up. With sending allowed, application e-mails and follow-ups also go out from this Gmail. The agent never reads or sends anything else.</Typography>
        {!gmail?.configured && <Alert severity="info">The server has no Google OAuth client configured (GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET). Outcomes will come only from portal "applied jobs" pages.</Alert>}
        <Stack direction="row" spacing={1} alignItems="center">
          {gmail?.connected ? (<>
            <Typography variant="body2">Connected: <b>{gmail.account}</b>{gmail.last_sync && ` · last sync ${new Date(gmail.last_sync).toLocaleString()}`}</Typography>
            <Button size="small" onClick={async () => { setMsg("Syncing mail…"); const r = await post("/api/gmail/triage"); setMsg(r.inbox ? `Mail sync — inbox: ${JSON.stringify(r.inbox)} · sent mail: ${JSON.stringify(r.mail?.sent_sync ?? r.mail)} · follow-ups: ${JSON.stringify(r.mail?.follow_ups ?? "—")} · alerts mined: ${JSON.stringify(r.alerts ?? "—")}` : `Server is running an older build (restart ./run.sh). Raw: ${JSON.stringify(r)}`); load(); }}>Sync mail now</Button>
            {gmail.can_send ? <Chip size="small" color="success" label="can send" />
              : <Button size="small" onClick={async () => { const r = await post("/api/gmail/connect?send=true"); location.href = r.url; }}>Allow sending</Button>}
            <Button size="small" color="warning" onClick={() => post("/api/gmail/disconnect").then(load)}>Disconnect</Button>
          </>) : (<>
            <Button variant="contained" disabled={!gmail?.configured} onClick={async () => { const r = await post(`/api/gmail/connect?send=${allowSend}`); location.href = r.url; }}>Connect Gmail</Button>
            <FormControlLabel control={<Checkbox checked={allowSend} onChange={(e) => setAllowSend(e.target.checked)} />} label="also allow sending application e-mails from this Gmail" />
          </>)}
        </Stack>
      </CardContent></Card>

      {me?.is_admin && (
        <Card variant="outlined" sx={{ borderColor: "error.main" }}><CardContent>
          <Typography variant="h6" gutterBottom>Operator</Typography>
          <FormControlLabel control={<Checkbox checked={flags?.paused === "1"} onChange={async (e) => { await post("/api/admin/flags", { key: "paused", value: e.target.checked ? "1" : "0" }); load(); }} />}
            label="Global kill switch — stop every user's runs immediately" />
        </CardContent></Card>
      )}
    </Stack>
  );
}
