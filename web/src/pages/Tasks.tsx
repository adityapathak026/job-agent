import { useEffect, useMemo, useState } from "react";
import { Box, Button, Chip, Collapse, Link, MenuItem, Select, Stack, TextField, Tooltip, Typography } from "@mui/material";
import { useNavigate, useSearchParams } from "react-router-dom";
import TaskAltRoundedIcon from "@mui/icons-material/TaskAltRounded";
import DoneAllRoundedIcon from "@mui/icons-material/DoneAllRounded";
import OpenInNewRoundedIcon from "@mui/icons-material/OpenInNewRounded";
import ExpandMoreRoundedIcon from "@mui/icons-material/ExpandMoreRounded";
import { post } from "../api";
import { tokens } from "../theme";
import { useApp } from "../components/AppContext";
import { useToast } from "../components/Toast";
import { EmptyState, PageHeader, TimeAgo } from "../components/ui";

const KIND: Record<string, { label: string; color: string; soft: string; blurb: string }> = {
  review:   { label: "Approve", color: tokens.sky, soft: tokens.skySoft, blurb: "Filled forms and drafted e-mails waiting for your go-ahead." },
  question: { label: "Answer", color: tokens.violet, soft: tokens.violetSoft, blurb: "A form asked something your profile does not cover. Your answer is saved and reused." },
  login:    { label: "Log in", color: tokens.amber, soft: tokens.amberSoft, blurb: "A portal session expired. Log in through the remote browser." },
  captcha:  { label: "Captcha", color: tokens.amber, soft: tokens.amberSoft, blurb: "A captcha appeared mid-application." },
  setup:    { label: "Set up", color: tokens.ink3, soft: tokens.muted, blurb: "Something is missing before the agent can run unattended." },
};

export default function Tasks() {
  const nav = useNavigate();
  const toast = useToast();
  const { tasks, refresh, loading } = useApp();
  const [params] = useSearchParams();
  const focus = Number(params.get("focus") || 0);
  useEffect(() => { if (focus) setTimeout(() => document.getElementById(`task-${focus}`)?.scrollIntoView({ behavior: "smooth", block: "center" }), 150); }, [focus, tasks.length]);
  const [answers, setAnswers] = useState<Record<number, string>>({});
  const [busy, setBusy] = useState<number | "all" | null>(null);
  const [expanded, setExpanded] = useState<Record<number, boolean>>({});

  const approvable = tasks.filter((t) => t.kind === "review" && !t.title.toLowerCase().includes("manual"));
  const groups = useMemo(() => {
    const order = ["review", "question", "login", "captcha", "setup"];
    return order.map((k) => ({ kind: k, items: tasks.filter((t) => t.kind === k) })).filter((g) => g.items.length);
  }, [tasks]);

  const resolve = async (t: any, body: any, ok: string) => {
    setBusy(t.id);
    try { const r = await post(`/api/tasks/${t.id}/resolve`, body); toast(r?.error ? `${ok}, but: ${r.error}` : ok, r?.error ? "warning" : "success"); await refresh(); }
    catch (e: any) { toast(e.message, "error"); } finally { setBusy(null); }
  };
  const approveAll = async (run: boolean) => {
    setBusy("all");
    try {
      const r = await post("/api/tasks/approve-all", { run });
      toast(`Approved ${r.approved}${r.emails_sent ? `, sent ${r.emails_sent} e-mail${r.emails_sent === 1 ? "" : "s"}` : ""}${run ? (r.run_started ? ". Run started." : ". Browser busy, they go out next run.") : ". They go out on the next run."}${r.errors?.length ? ` Problems: ${r.errors.join("; ")}` : ""}`, r.errors?.length ? "warning" : "success");
      await refresh();
    } catch (e: any) { toast(e.message, "error"); } finally { setBusy(null); }
  };

  return (
    <Stack spacing={2.5}>
      <PageHeader title="Needs you" subtitle="Everything here is something the agent refused to guess. Answers are saved to your profile and never asked again."
        actions={approvable.length > 1 && <>
          <Button variant="outlined" disabled={busy === "all"} onClick={() => approveAll(false)}>Approve all ({approvable.length})</Button>
          <Button variant="contained" disabled={busy === "all"} startIcon={<DoneAllRoundedIcon />} onClick={() => approveAll(true)}>Approve all & run now</Button>
        </>} />

      {!loading && !tasks.length && <EmptyState icon={<TaskAltRoundedIcon />} title="Nothing is waiting on you" body="The agent is fully autonomous right now. Approvals, logins and questions will appear here the moment it needs a human." action={<Button variant="outlined" onClick={() => nav("/")}>Back to overview</Button>} />}

      {groups.map((g) => {
        const k = KIND[g.kind] || KIND.setup;
        return (
          <Box key={g.kind}>
            <Stack direction="row" spacing={1} alignItems="baseline" sx={{ mb: 1 }}>
              <Typography variant="h6">{k.label}</Typography>
              <Typography variant="caption">{g.items.length} · {k.blurb}</Typography>
            </Stack>
            <Stack spacing={1}>
              {g.items.map((t, i) => {
                const e = t.payload?.email;
                const manual = t.title.toLowerCase().includes("manual");
                const open = expanded[t.id] ?? (g.items.length <= 3);
                return (
                  <Box key={t.id} id={`task-${t.id}`} sx={{ bgcolor: tokens.surface, border: `1px solid ${focus === t.id ? k.color : tokens.line}`, borderLeft: `3px solid ${k.color}`, borderRadius: 2, p: 2, animation: `rise .3s ease ${Math.min(i, 8) * 40}ms both`, boxShadow: focus === t.id ? `0 0 0 3px ${k.soft}` : "none" }}>
                    <Stack direction="row" spacing={1.5} alignItems="flex-start">
                      <Box sx={{ flex: 1, minWidth: 0 }}>
                        <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap" useFlexGap>
                          {e && <Chip size="small" label={e.kind === "follow_up" ? "follow-up e-mail" : "application e-mail"} sx={{ bgcolor: k.soft, color: k.color }} />}
                          <Typography variant="subtitle1" sx={{ lineHeight: 1.3 }}>{t.title}</Typography>
                          <TimeAgo iso={t.created_at} />
                        </Stack>
                        {t.payload?.company && <Typography variant="body2" color="text.secondary">{t.payload.company} — {t.payload.title}{t.payload.url && <> · <Link href={t.payload.url} target="_blank" rel="noreferrer">posting <OpenInNewRoundedIcon sx={{ fontSize: 12, verticalAlign: "middle" }} /></Link></>}</Typography>}
                      </Box>
                      {(e || t.payload?.answers) && <Tooltip title={open ? "Collapse" : "Show details"}><Button size="small" onClick={() => setExpanded({ ...expanded, [t.id]: !open })} endIcon={<ExpandMoreRoundedIcon sx={{ transform: open ? "rotate(180deg)" : "none", transition: "transform .2s" }} />}>{open ? "Hide" : "Details"}</Button></Tooltip>}
                    </Stack>

                    {e && <Collapse in={open}><Box sx={{ mt: 1.5, p: 1.5, bgcolor: tokens.surfaceAlt, borderRadius: 2, border: `1px solid ${tokens.line}` }}>
                      <Typography variant="body2"><b>To:</b> {e.to}{e.kind === "follow_up" ? " · reply in the original thread, no attachment" : ` · résumé attached: ${e.resume || "primary"}`}</Typography>
                      <Typography variant="body2"><b>Subject:</b> {e.subject}</Typography>
                      <Typography variant="body2" component="pre" sx={{ whiteSpace: "pre-wrap", fontFamily: "inherit", mt: 1, mb: 0, maxHeight: 260, overflow: "auto", color: tokens.ink2 }}>{e.body}</Typography>
                    </Box></Collapse>}
                    {!e && t.payload?.answers && Object.keys(t.payload.answers).length > 0 && <Collapse in={open}><Box sx={{ mt: 1.5, p: 1.5, bgcolor: tokens.surfaceAlt, borderRadius: 2, border: `1px solid ${tokens.line}` }}>
                      <Typography variant="caption">Answers the agent filled</Typography>
                      {Object.entries(t.payload.answers).filter(([k2]) => !k2.startsWith("_")).map(([k2, v]) => <Typography key={k2} variant="body2">• {k2}: <b>{String(v)}</b></Typography>)}
                    </Box></Collapse>}

                    <Stack direction="row" spacing={1} alignItems="center" sx={{ mt: 1.5 }} flexWrap="wrap" useFlexGap>
                      {t.kind === "question" && (<>
                        {t.payload?.options?.length ? (
                          <Select size="small" value={answers[t.id] || ""} displayEmpty onChange={(ev) => setAnswers({ ...answers, [t.id]: ev.target.value })} sx={{ minWidth: 260 }}>
                            <MenuItem value="" disabled>choose…</MenuItem>
                            {t.payload.options.map((o: string) => <MenuItem key={o} value={o}>{o}</MenuItem>)}
                          </Select>
                        ) : <TextField placeholder="your answer" value={answers[t.id] || ""} onChange={(ev) => setAnswers({ ...answers, [t.id]: ev.target.value })} sx={{ minWidth: 320 }} onKeyDown={(ev) => ev.key === "Enter" && answers[t.id] && resolve(t, { answer: answers[t.id] }, "Saved. The agent retries on the next run.")} />}
                        <Button variant="contained" disabled={!answers[t.id] || busy === t.id} onClick={() => resolve(t, { answer: answers[t.id] }, "Saved. The agent retries on the next run.")}>Save & retry</Button>
                        <Button disabled={busy === t.id} onClick={() => resolve(t, { approve: false }, "Skipped this job")}>Skip this job</Button>
                      </>)}
                      {t.kind === "review" && e && (<>
                        <Button variant="contained" disabled={busy === t.id} onClick={() => resolve(t, { approve: true }, "E-mail sent")}>Send this e-mail</Button>
                        <Button disabled={busy === t.id} onClick={() => resolve(t, { approve: false }, "Draft discarded. The application is unchanged.")}>Skip</Button>
                      </>)}
                      {t.kind === "review" && !e && manual && (<>
                        <Button variant="contained" href={t.payload?.url} target="_blank" rel="noreferrer" endIcon={<OpenInNewRoundedIcon />}>Open & apply manually</Button>
                        <Button disabled={busy === t.id} onClick={() => resolve(t, { done: true }, "Marked as applied")}>I applied</Button>
                        <Button disabled={busy === t.id} onClick={() => resolve(t, { approve: false }, "Skipped")}>Skip</Button>
                      </>)}
                      {t.kind === "review" && !e && !manual && (<>
                        <Button variant="contained" disabled={busy === t.id} onClick={() => resolve(t, { approve: true }, "Approved. It goes out on the next run.")}>Approve & submit next run</Button>
                        <Button disabled={busy === t.id} onClick={() => resolve(t, { approve: false }, "Skipped this job")}>Skip</Button>
                      </>)}
                      {(t.kind === "login" || t.kind === "captcha") && (<>
                        <Button variant="contained" onClick={() => nav(`/portals?open=${t.payload?.portal || ""}&url=${encodeURIComponent(t.payload?.url || "")}`)}>Open remote browser</Button>
                        <Button disabled={busy === t.id} onClick={() => resolve(t, { done: true }, "Done. The agent retries on the next run.")}>Done</Button>
                      </>)}
                      {t.kind === "setup" && (<>
                        {t.payload?.missing && <Typography variant="body2">Missing: {t.payload.missing.join(", ")}</Typography>}
                        <Button variant="contained" onClick={() => nav(t.payload?.page || "/profile")}>{t.payload?.page === "/settings" ? "Go to settings" : "Go to profile"}</Button>
                        <Button disabled={busy === t.id} onClick={() => resolve(t, { done: true }, "Dismissed")}>Dismiss</Button>
                      </>)}
                    </Stack>
                  </Box>
                );
              })}
            </Stack>
          </Box>
        );
      })}
    </Stack>
  );
}
