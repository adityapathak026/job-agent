import { useEffect, useState } from "react";
import { Alert, Button, Card, CardContent, Chip, Link, MenuItem, Select, Stack, TextField, Typography } from "@mui/material";
import { useNavigate } from "react-router-dom";
import { api, post } from "../api";

export default function Tasks() {
  const nav = useNavigate();
  const [tasks, setTasks] = useState<any[]>([]);
  const [answers, setAnswers] = useState<Record<number, string>>({});
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);
  const load = () => api("/api/tasks").then(setTasks);
  useEffect(() => { load(); }, []);
  const resolve = async (id: number, body: any) => { await post(`/api/tasks/${id}/resolve`, body); load(); };
  // Approvals the agent can act on itself; manual hand-offs need a human and stay out of "Approve all".
  const approvable = tasks.filter((t) => t.kind === "review" && !t.title.toLowerCase().includes("manual"));
  const approveAll = async (run: boolean) => {
    setBusy(true); setMsg("");
    try {
      const r = await post("/api/tasks/approve-all", { run });
      setMsg(`Approved ${r.approved}${r.emails_sent ? `, sent ${r.emails_sent} e-mail${r.emails_sent === 1 ? "" : "s"}` : ""}` +
        (run ? (r.run_started ? ". Run started — approved forms are being submitted now." : ". Could not start a run (browser busy); they will go out on the next run.") : ". They will be submitted on the next run.") +
        (r.errors?.length ? ` Problems: ${r.errors.join("; ")}` : ""));
    } catch (e: any) { setMsg(e.message); }
    setBusy(false); load();
  };

  return (
    <Stack spacing={2}>
      <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap" useFlexGap>
        <Typography variant="h5" fontWeight={700} sx={{ flex: 1 }}>Needs you</Typography>
        {approvable.length > 1 && (<>
          <Button variant="outlined" disabled={busy} onClick={() => approveAll(false)}>Approve all ({approvable.length})</Button>
          <Button variant="contained" disabled={busy} onClick={() => approveAll(true)}>Approve all & run now</Button>
        </>)}
      </Stack>
      <Typography color="text.secondary">Everything here is something the agent refused to guess. Answers are saved to your profile and never asked again.</Typography>
      {msg && <Alert severity="info" onClose={() => setMsg("")}>{msg}</Alert>}
      {!tasks.length && <Alert severity="success">Nothing pending. The agent is fully autonomous right now.</Alert>}
      {tasks.map((t) => (
        <Card key={t.id} variant="outlined"><CardContent>
          <Stack spacing={1.5}>
            <Stack direction="row" spacing={1} alignItems="center">
              <Chip size="small" label={t.payload?.email ? (t.payload.email.kind === "follow_up" ? "follow-up e-mail" : "e-mail") : t.kind} color={t.kind === "login" || t.kind === "captcha" ? "warning" : "default"} />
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
            {t.kind === "review" && t.payload?.email && (
              <Stack spacing={1}>
                <Typography variant="body2"><b>To:</b> {t.payload.email.to}{t.payload.email.kind === "follow_up" ? " · sent as a reply in the original thread, no attachment" : ` · Résumé attached: ${t.payload.email.resume || "primary"}`}</Typography>
                <Typography variant="body2"><b>Subject:</b> {t.payload.email.subject}</Typography>
                <Typography variant="body2" component="pre" sx={{ whiteSpace: "pre-wrap", fontFamily: "inherit", bgcolor: "#f5f6f8", p: 1.5, borderRadius: 1, maxHeight: 260, overflow: "auto", m: 0 }}>{t.payload.email.body}</Typography>
                <Stack direction="row" spacing={1}>
                  <Button variant="contained" onClick={() => resolve(t.id, { approve: true })}>Send this e-mail</Button>
                  <Button onClick={() => resolve(t.id, { approve: false })}>Skip</Button>
                </Stack>
              </Stack>
            )}
            {t.kind === "review" && !t.payload?.email && (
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
                <Button variant="contained" onClick={() => nav(t.payload?.page || "/profile")}>{t.payload?.page === "/settings" ? "Go to settings" : "Go to profile"}</Button>
                <Button onClick={() => resolve(t.id, { done: true })}>Dismiss</Button>
              </Stack>
            )}
          </Stack>
        </CardContent></Card>
      ))}
    </Stack>
  );
}
