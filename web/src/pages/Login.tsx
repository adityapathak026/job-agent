import { useEffect, useState } from "react";
import { Alert, Box, Button, Card, CardContent, Stack, Tab, Tabs, TextField, Typography } from "@mui/material";
import { useNavigate } from "react-router-dom";
import { login, register } from "../api";

export default function Login() {
  const nav = useNavigate();
  const [tab, setTab] = useState(0);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [err, setErr] = useState("");
  const [invite, setInvite] = useState("");
  const [inviteRequired, setInviteRequired] = useState(false);

  useEffect(() => {
    fetch("/api/auth/policy").then((r) => r.json()).then((p) => setInviteRequired(!!p.invite_required)).catch(() => {});
  }, []);

  const submit = async () => {
    setErr("");
    try {
      if (tab === 0) await login(email, password);
      else await register(email, password, name, invite);
      nav(tab === 0 ? "/" : "/profile");
      location.reload();
    } catch (e: any) {
      setErr(e.message);
    }
  };

  return (
    <Box sx={{ minHeight: "100vh", display: "grid", placeItems: "center", bgcolor: "#f5f6f8" }}>
      <Card sx={{ width: 400 }}>
        <CardContent>
          <Typography variant="h5" fontWeight={700} gutterBottom>Job Agent</Typography>
          <Typography variant="body2" color="text.secondary" gutterBottom>
            Finds roles that fit you, applies, and tracks every outcome.
          </Typography>
          <Tabs value={tab} onChange={(_, v) => setTab(v)} sx={{ mb: 2 }}><Tab label="Sign in" /><Tab label="Create account" /></Tabs>
          <Stack spacing={2}>
            {tab === 1 && <TextField label="Name" value={name} onChange={(e) => setName(e.target.value)} />}
            {tab === 1 && inviteRequired && <TextField label="Invite code" value={invite} onChange={(e) => setInvite(e.target.value)} helperText="This server is invite-only. Ask whoever runs it." />}
            <TextField label="Email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} />
            <TextField label="Password" type="password" value={password} onChange={(e) => setPassword(e.target.value)} onKeyDown={(e) => e.key === "Enter" && submit()} />
            {err && <Alert severity="error">{err}</Alert>}
            <Button variant="contained" onClick={submit}>{tab === 0 ? "Sign in" : "Create account"}</Button>
          </Stack>
        </CardContent>
      </Card>
    </Box>
  );
}
