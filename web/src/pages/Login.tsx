import { useEffect, useState } from "react";
import { Alert, Box, Button, Stack, Tab, Tabs, TextField, Typography } from "@mui/material";
import { useNavigate } from "react-router-dom";
import { login, register } from "../api";
import { fonts, tokens } from "../theme";

const POINTS = [
  ["Finds the roles", "Searches your portals and job-alert mail every day, scores each posting against your profile, and applies above your threshold."],
  ["Never guesses", "Only facts from your profile go on a form. Anything else becomes a question for you, and your answer is remembered."],
  ["Closes the loop", "Reads recruiter replies, follows up in the same thread when nobody answers, and keeps an audit trail of every submission."],
];

export default function Login() {
  const nav = useNavigate();
  const [tab, setTab] = useState(0);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [invite, setInvite] = useState("");
  const [inviteRequired, setInviteRequired] = useState(false);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => { fetch("/api/auth/policy").then((r) => r.json()).then((p) => setInviteRequired(!!p.invite_required)).catch(() => {}); }, []);
  const submit = async () => {
    setErr(""); setBusy(true);
    try { if (tab === 0) await login(email, password); else await register(email, password, name, invite); nav(tab === 0 ? "/" : "/profile"); location.reload(); }
    catch (e: any) { setErr(e.message); } finally { setBusy(false); }
  };
  return (
    <Box sx={{ minHeight: "100vh", display: "grid", gridTemplateColumns: { xs: "1fr", md: "1.1fr 1fr" } }}>
      <Box sx={{ display: { xs: "none", md: "flex" }, flexDirection: "column", justifyContent: "space-between", p: 6, bgcolor: tokens.ink, color: "#fff", position: "relative", overflow: "hidden" }}>
        <Box sx={{ position: "absolute", inset: 0, backgroundImage: `radial-gradient(circle at 20% 20%, ${tokens.signal}33, transparent 45%), radial-gradient(circle at 80% 90%, #2457C533, transparent 40%)` }} />
        <Stack direction="row" spacing={1.25} alignItems="center" sx={{ position: "relative" }}>
          <Box sx={{ width: 34, height: 34, borderRadius: 2, bgcolor: "#fff", color: tokens.ink, display: "grid", placeItems: "center", fontFamily: fonts.display, fontWeight: 700, letterSpacing: "-0.04em" }}>ja</Box>
          <Typography sx={{ fontFamily: fonts.display, fontWeight: 600 }}>Job Agent</Typography>
        </Stack>
        <Box sx={{ position: "relative", maxWidth: 520 }}>
          <Typography sx={{ fontFamily: fonts.display, fontSize: 44, lineHeight: 1.05, fontWeight: 600, letterSpacing: "-0.03em", mb: 4 }}>A recruiter-grade assistant that applies while you sleep, and tells you exactly what it did.</Typography>
          <Stack spacing={2.5}>
            {POINTS.map(([h, b], i) => (
              <Box key={h} sx={{ display: "flex", gap: 2, animation: `rise .5s ease ${150 + i * 90}ms both` }}>
                <Typography sx={{ fontFamily: fonts.mono, color: tokens.signal, fontSize: 13, pt: 0.4 }}>0{i + 1}</Typography>
                <Box><Typography sx={{ fontWeight: 600 }}>{h}</Typography><Typography variant="body2" sx={{ color: "#B8BCC6" }}>{b}</Typography></Box>
              </Box>
            ))}
          </Stack>
        </Box>
        <Typography variant="caption" sx={{ position: "relative", color: "#8A8F99" }}>Self-hosted. Your résumé, sessions and keys stay on this server.</Typography>
      </Box>
      <Box sx={{ display: "grid", placeItems: "center", p: 3 }}>
        <Box sx={{ width: "100%", maxWidth: 400, animation: "rise .4s ease both" }}>
          <Typography variant="h3" sx={{ mb: 0.5 }}>{tab === 0 ? "Welcome back" : "Create your account"}</Typography>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 3 }}>{tab === 0 ? "Sign in to see what the agent has been doing." : "The first account on this server becomes its admin."}</Typography>
          <Tabs value={tab} onChange={(_, v) => setTab(v)} sx={{ mb: 2 }}><Tab label="Sign in" /><Tab label="Create account" /></Tabs>
          <Stack spacing={1.5}>
            {tab === 1 && <TextField label="Name" value={name} onChange={(e) => setName(e.target.value)} autoFocus />}
            <TextField label="Email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoFocus={tab === 0} />
            <TextField label="Password" type="password" value={password} onChange={(e) => setPassword(e.target.value)} onKeyDown={(e) => e.key === "Enter" && submit()} helperText={tab === 1 ? "at least 8 characters" : undefined} />
            {tab === 1 && inviteRequired && <TextField label="Invite code" value={invite} onChange={(e) => setInvite(e.target.value)} helperText="This server is invite-only. Ask whoever runs it." />}
            {err && <Alert severity="error">{err}</Alert>}
            <Button variant="contained" size="large" disabled={busy || !email || !password} onClick={submit}>{busy ? "…" : tab === 0 ? "Sign in" : "Create account"}</Button>
          </Stack>
        </Box>
      </Box>
    </Box>
  );
}
