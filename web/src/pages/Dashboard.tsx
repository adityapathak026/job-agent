import { useEffect, useState } from "react";
import { Alert, Box, Button, Card, CardContent, Chip, Grid, LinearProgress, Stack, Switch, Typography } from "@mui/material";
import PlayArrowIcon from "@mui/icons-material/PlayArrow";
import { api, post, STATUS_COLORS } from "../api";
import { Link } from "react-router-dom";

function Stat({ label, value, hint }: { label: string; value: any; hint?: string }) {
  return (
    <Card variant="outlined"><CardContent>
      <Typography variant="overline" color="text.secondary">{label}</Typography>
      <Typography variant="h4" fontWeight={700}>{value ?? 0}</Typography>
      {hint && <Typography variant="caption" color="text.secondary">{hint}</Typography>}
    </CardContent></Card>
  );
}

export default function Dashboard() {
  const [s, setS] = useState<any>(null);
  const [err, setErr] = useState("");
  const load = () => api("/api/summary").then(setS).catch((e) => setErr(e.message));
  useEffect(() => { load(); const id = setInterval(load, 15000); return () => clearInterval(id); }, []);

  if (!s) return <LinearProgress />;
  const c = s.counts || {};
  const live = (c.applied || 0) + (c.screening || 0) + (c.interviewing || 0) + (c.offer || 0);
  const canRun = !s.running && !s.global_paused && !s.user_paused;

  return (
    <Stack spacing={3}>
      <Stack direction="row" alignItems="center" justifyContent="space-between">
        <Typography variant="h5" fontWeight={700}>Dashboard</Typography>
        <Stack direction="row" spacing={2} alignItems="center">
          <Stack direction="row" alignItems="center">
            <Typography variant="body2">Agent {s.user_paused ? "paused" : "active"}</Typography>
            <Switch checked={!s.user_paused} onChange={async (e) => { await post("/api/profile/pause", { paused: !e.target.checked, reason: "dashboard" }); load(); }} />
          </Stack>
          <Button variant="contained" startIcon={<PlayArrowIcon />} disabled={!canRun}
            onClick={async () => { try { await post("/api/runs"); load(); } catch (e: any) { setErr(e.message); } }}>
            {s.running ? "Running…" : "Run now"}
          </Button>
        </Stack>
      </Stack>
      {err && <Alert severity="error" onClose={() => setErr("")}>{err}</Alert>}
      {s.global_paused && <Alert severity="warning">Global kill switch is on — no runs will start for any user.</Alert>}
      {s.running && <LinearProgress />}
      {s.open_tasks > 0 && <Alert severity="warning" action={<Button component={Link} to="/tasks" size="small">Open</Button>}>
        {s.open_tasks} item{s.open_tasks > 1 ? "s" : ""} need you — logins, questions or approvals the agent could not resolve itself.
      </Alert>}

      <Grid container spacing={2}>
        <Grid item xs={6} md={3}><Stat label="Applied (24h)" value={s.applied_last_24h} /></Grid>
        <Grid item xs={6} md={3}><Stat label="Live pipeline" value={live} hint="applied · screening · interviewing · offer" /></Grid>
        <Grid item xs={6} md={3}><Stat label="Interviewing" value={c.interviewing} /></Grid>
        <Grid item xs={6} md={3}><Stat label="Shortlisted (queue)" value={c.shortlisted} /></Grid>
      </Grid>

      <Grid container spacing={2}>
        <Grid item xs={12} md={6}>
          <Card variant="outlined"><CardContent>
            <Typography variant="h6" gutterBottom>By status</Typography>
            <Stack direction="row" flexWrap="wrap" gap={1}>
              {Object.entries(c).map(([k, v]) => <Chip key={k} label={`${k} ${v}`} color={STATUS_COLORS[k] || "default"} variant="outlined" />)}
              {!Object.keys(c).length && <Typography color="text.secondary">Nothing tracked yet. Connect a portal and run.</Typography>}
            </Stack>
          </CardContent></Card>
        </Grid>
        <Grid item xs={12} md={6}>
          <Card variant="outlined"><CardContent>
            <Typography variant="h6" gutterBottom>Connections</Typography>
            <Stack spacing={1}>
              <Typography variant="body2">Portals: {Object.entries(s.portals || {}).map(([k, v]) => <Chip key={k} size="small" sx={{ mr: .5 }} label={`${k}: ${v}`} color={v === "connected" ? "success" : "default"} />)}
                {!Object.keys(s.portals || {}).length && <Button component={Link} to="/portals" size="small">connect portals</Button>}</Typography>
              <Typography variant="body2">Gmail: {s.gmail.connected ? `connected (${s.gmail.account})` : "not connected — outcomes come only from portal pages"}</Typography>
              <Typography variant="body2">LLM: free tier {s.llm.openrouter.key ? `${s.llm.openrouter.models} models` : "no key"} · Claude {s.llm.anthropic.configured ? s.llm.anthropic.model : "not configured"}</Typography>
            </Stack>
          </CardContent></Card>
        </Grid>
      </Grid>

      {s.gmail.needs_reply?.length > 0 && (
        <Card variant="outlined"><CardContent>
          <Typography variant="h6" gutterBottom>Mail that needs your reply</Typography>
          <Typography variant="caption" color="text.secondary">Replies to recruiters are yours to write; the agent only points them out.</Typography>
          {s.gmail.needs_reply.map((m: any) => (
            <Box key={m.id} sx={{ py: 1, borderBottom: "1px solid #eee" }}>
              <Chip size="small" label={m.bucket} sx={{ mr: 1 }} /><b>{m.subject}</b> <Typography variant="caption" color="text.secondary">{m.sender}{m.received_at && ` · ${new Date(m.received_at).toLocaleDateString()}`}</Typography>
              {m.link && <Button size="small" href={m.link} target="_blank" rel="noreferrer" sx={{ ml: 1 }}>Open in Gmail</Button>}
              <Typography variant="body2">{m.summary}</Typography>
            </Box>
          ))}
        </CardContent></Card>
      )}

      {s.last_run && (
        <Card variant="outlined"><CardContent>
          <Typography variant="h6" gutterBottom>Last run · {s.last_run.status} · {new Date(s.last_run.started_at).toLocaleString()}</Typography>
          <Typography component="pre" variant="body2" sx={{ whiteSpace: "pre-wrap", fontFamily: "ui-monospace, monospace" }}>{s.last_run.report || "(no report yet)"}</Typography>
        </CardContent></Card>
      )}
    </Stack>
  );
}
