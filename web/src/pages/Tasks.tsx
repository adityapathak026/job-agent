import { useEffect, useState } from "react";
import { Alert, Button, Card, CardContent, Chip, Link, MenuItem, Select, Stack, TextField, Typography } from "@mui/material";
import { useNavigate } from "react-router-dom";
import { api, post } from "../api";

export default function Tasks() {
  const nav = useNavigate();
  const [tasks, setTasks] = useState<any[]>([]);
  const [answers, setAnswers] = useState<Record<number, string>>({});
  const load = () => api("/api/tasks").then(setTasks);
  useEffect(() => { load(); }, []);
  const resolve = async (id: number, body: any) => { await post(`/api/tasks/${id}/resolve`, body); load(); };

  return (
    <Stack spacing={2}>
      <Typography variant="h5" fontWeight={700}>Needs you</Typography>
      <Typography color="text.secondary">Everything here is something the agent refused to guess. Answers are saved to your profile and never asked again.</Typography>
      {!tasks.length && <Alert severity="success">Nothing pending. The agent is fully autonomous right now.</Alert>}
      {tasks.map((t) => (
        <Card key={t.id} variant="outlined"><CardContent>
          <Stack spacing={1.5}>
            <Stack direction="row" spacing={1} alignItems="center">
              <Chip size="small" label={t.kind} color={t.kind === "login" || t.kind === "captcha" ? "warning" : "default"} />
              <Typography fontWeight={600}>{t.title}</Typography>
            </Stack>
            {t.payload?.company && <Typography variant="body2" color="text.secondary">{t.payload.company} — {t.payload.title} · <Link href={t.payload.url} target="_blank" rel="noreferrer">posting</Link></Typography>}
            {t.kind === "question" && (
              <Stack direction="row" spacing={1}>
                {t.payload?.options?.length ? (
                  <Select size="small" value={answers[t.id] || ""} displayEmpty onChange={(e) => setAnswers({ ...answers, [t.id]: e.target.value })} sx={{ minWidth: 260 }}>
                    <MenuItem value="" disabled>choose…</MenuItem>
                    {t.payload.options.map((o: string) => <MenuItem key={o} value={o}>{o}</MenuItem>)}
                  </Select>
                ) : (
                  <TextField size="small" placeholder="your answer" value={answers[t.id] || ""} onChange={(e) => setAnswers({ ...answers, [t.id]: e.target.value })} sx={{ minWidth: 360 }} />
                )}
                <Button variant="contained" disabled={!answers[t.id]} onClick={() => resolve(t.id, { answer: answers[t.id] })}>Save & retry</Button>
                <Button onClick={() => resolve(t.id, { approve: false })}>Skip this job</Button>
              </Stack>
            )}
            {t.kind === "review" && (
              <Stack spacing={1}>
                {t.payload?.answers && Object.entries(t.payload.answers).map(([k, v]) => <Typography key={k} variant="body2">• {k}: <b>{String(v)}</b></Typography>)}
                <Stack direction="row" spacing={1}>
                  {t.title.toLowerCase().includes("manual") ? (
                    <><Button variant="contained" href={t.payload?.url} target="_blank">Open & apply manually</Button>
                      <Button onClick={() => resolve(t.id, { done: true })}>I applied</Button>
                      <Button onClick={() => resolve(t.id, { approve: false })}>Skip</Button></>
                  ) : (
                    <><Button variant="contained" onClick={() => resolve(t.id, { approve: true })}>Approve & submit next run</Button>
                      <Button onClick={() => resolve(t.id, { approve: false })}>Skip</Button></>
                  )}
                </Stack>
              </Stack>
            )}
            {(t.kind === "login" || t.kind === "captcha") && (
              <Stack direction="row" spacing={1}>
                <Button variant="contained" onClick={() => nav(`/portals?open=${t.payload?.portal || ""}&url=${encodeURIComponent(t.payload?.url || "")}`)}>Open remote browser</Button>
                <Button onClick={() => resolve(t.id, { done: true })}>Done</Button>
              </Stack>
            )}
            {t.kind === "setup" && (
              <Stack direction="row" spacing={1} alignItems="center">
                {t.payload?.missing && <Typography variant="body2">Missing: {t.payload.missing.join(", ")}</Typography>}
                <Button variant="contained" onClick={() => nav("/profile")}>Go to profile</Button>
                <Button onClick={() => resolve(t.id, { done: true })}>Dismiss</Button>
              </Stack>
            )}
          </Stack>
        </CardContent></Card>
      ))}
    </Stack>
  );
}
