import { useEffect, useState } from "react";
import { Alert, Button, Card, CardContent, Checkbox, FormControlLabel, Grid, LinearProgress, MenuItem, Select, Stack, TextField, Typography } from "@mui/material";
import { api, post, put } from "../api";

const PORTALS = ["linkedin", "naukri", "shine", "indeed", "wellfound"];

export default function Settings() {
  const [p, setP] = useState<any>(null);
  const [gmail, setGmail] = useState<any>(null);
  const [me, setMe] = useState<any>(null);
  const [flags, setFlags] = useState<any>(null);
  const [msg, setMsg] = useState(location.search.includes("gmail=connected") ? "Gmail connected." : "");
  const load = async () => {
    setP((await api("/api/profile")).profile); setGmail(await api("/api/gmail/status")); const m = await api("/api/auth/me"); setMe(m);
    if (m.is_admin) setFlags(await api("/api/admin/flags").catch(() => null));
  };
  useEffect(() => { load(); }, []);
  if (!p) return <LinearProgress />;
  const s = p.submission;
  const setS = (k: string, v: any) => setP({ ...p, submission: { ...s, [k]: v } });
  const save = async () => { try { await put("/api/profile", p); setMsg("Saved."); } catch (e: any) { setMsg(e.message); } };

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
          <Grid item xs={12}>
            <Typography variant="subtitle2">Portals to search</Typography>
            {PORTALS.map((n) => <FormControlLabel key={n} control={<Checkbox checked={s.portals.includes(n)} onChange={(e) => setS("portals", e.target.checked ? [...s.portals, n] : s.portals.filter((x: string) => x !== n))} />} label={n} />)}
            <FormControlLabel control={<Checkbox checked={!!s.ats_enabled} onChange={(e) => setS("ats_enabled", e.target.checked)} />} label="Also apply on company career pages (Greenhouse, Lever, Ashby…)" />
          </Grid>
        </Grid>
        <Typography variant="caption" color="text.secondary">Hard stops that always block a submit regardless of mode: résumé not attached, a required question with no profile fact, payment or ID-document fields, captcha, duplicate role, daily cap.</Typography>
        <Stack direction="row" sx={{ mt: 2 }}><Button variant="contained" onClick={save}>Save</Button></Stack>
      </CardContent></Card>

      <Card variant="outlined"><CardContent>
        <Typography variant="h6" gutterBottom>Gmail (outcome tracking)</Typography>
        <Typography variant="body2" color="text.secondary" gutterBottom>Read-only. The agent classifies recruiter mail (rejection, interview, offer…) and moves your applications forward. It never sends mail.</Typography>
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
