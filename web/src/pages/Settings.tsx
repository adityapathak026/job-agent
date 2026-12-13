import { useEffect, useState } from "react";
import { Alert, Button, Card, CardContent, Checkbox, FormControlLabel, Grid, LinearProgress, MenuItem, Select, Stack, TextField, Typography } from "@mui/material";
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
  const [msg, setMsg] = useState(location.search.includes("gmail=connected") ? "Gmail connected." : "");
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
        <Typography variant="h6" gutterBottom>E-mail account (sending applications)</Typography>
        <Typography variant="body2" color="text.secondary" gutterBottom>
          When a posting lists a recruiter's address, the agent can e-mail your application with the résumé attached, from <b>your own mailbox</b>.
          The password is encrypted on this server and only used to send. For Gmail, create an App Password at myaccount.google.com/apppasswords and use smtp.gmail.com, port 587.
        </Typography>
        {mail?.configured ? (
          <Stack direction="row" spacing={1} alignItems="center">
            <Typography variant="body2">Sending as <b>{mail.from_addr}</b> via {mail.host}:{mail.port}</Typography>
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
        <Typography variant="h6" gutterBottom>Gmail (outcome tracking)</Typography>
        <Typography variant="body2" color="text.secondary" gutterBottom>Read-only. The agent classifies recruiter mail (rejection, interview, offer…) and moves your applications forward. Sending is handled separately by the e-mail account above.</Typography>
        {!gmail?.configured && <Alert severity="info">The server has no Google OAuth client configured (GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET). Outcomes will come only from portal "applied jobs" pages.</Alert>}
        <Stack direction="row" spacing={1} alignItems="center">
          {gmail?.connected ? (<>
            <Typography variant="body2">Connected: <b>{gmail.account}</b>{gmail.last_sync && ` · last sync ${new Date(gmail.last_sync).toLocaleString()}`}</Typography>
            <Button size="small" onClick={async () => { const r = await post("/api/gmail/triage"); setMsg(`Triage: ${JSON.stringify(r)}`); load(); }}>Triage now</Button>
            <Button size="small" color="warning" onClick={() => post("/api/gmail/disconnect").then(load)}>Disconnect</Button>
          </>) : (
            <Button variant="contained" disabled={!gmail?.configured} onClick={async () => { const r = await post("/api/gmail/connect"); location.href = r.url; }}>Connect Gmail</Button>
          )}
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
