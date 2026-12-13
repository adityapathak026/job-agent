import { useEffect, useState } from "react";
import { Alert, Box, Button, Chip, Grid, Link as MLink, Stack, Tooltip, Typography } from "@mui/material";
import { Link, useNavigate } from "react-router-dom";
import SendRoundedIcon from "@mui/icons-material/SendRounded";
import ForumRoundedIcon from "@mui/icons-material/ForumRounded";
import PendingActionsRoundedIcon from "@mui/icons-material/PendingActionsRounded";
import TrendingUpRoundedIcon from "@mui/icons-material/TrendingUpRounded";
import OpenInNewRoundedIcon from "@mui/icons-material/OpenInNewRounded";
import { api, post } from "../api";
import { useToast } from "../components/Toast";
import { fonts, tokens } from "../theme";
import { useApp } from "../components/AppContext";
import AgentPulse from "../components/AgentPulse";
import JobPanel from "../components/JobPanel";
import { DailyBars, HBars } from "../components/charts";
import { EmptyState, PageHeader, Panel, SkeletonRows, SkeletonStats, Stat, StatusChip, TimeAgo, sourceLabel, statusMeta } from "../components/ui";

function greeting(name?: string) {
  const h = new Date().getHours();
  const g = h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening";
  return name ? `${g}, ${name.split(" ")[0]}` : g;
}

export default function Dashboard() {
  const { summary: s, tasks, me, loading, refresh } = useApp();
  const nav = useNavigate();
  const [stats, setStats] = useState<any>(null);
  const [activity, setActivity] = useState<any[] | null>(null);
  const [sel, setSel] = useState<any>(null);
  const [insights, setInsights] = useState<any>(null);
  const [upcoming, setUpcoming] = useState<any[]>([]);
  const toast = useToast();
  const loadExtras = () => {
    api("/api/stats").then(setStats).catch(() => {}); api("/api/activity").then(setActivity).catch(() => setActivity([]));
    api("/api/insights").then(setInsights).catch(() => {});
    api("/api/applications?status=screening,interviewing,offer&limit=200").then((rows) => setUpcoming(rows.filter((r: any) => r.submission?.interview?.start && new Date(r.submission.interview.start).getTime() > Date.now() - 3600e3).sort((a: any, b: any) => a.submission.interview.start.localeCompare(b.submission.interview.start)))).catch(() => {});
  };
  useEffect(() => { loadExtras(); }, [s?.last_run?.id, s?.counts?.applied]);
  const openApp = async (id: number) => { const rows = await api(`/api/applications?limit=1000`); const a = rows.find((x: any) => x.id === id); if (a) setSel(a); };

  if (loading || !s) return <Stack spacing={3}><PageHeader title="Overview" /><SkeletonStats /><SkeletonRows rows={4} height={64} /></Stack>;
  const c = s.counts || {};
  const live = (c.applied || 0) + (c.incomplete || 0) + (c.screening || 0) + (c.interviewing || 0) + (c.offer || 0);
  const conversations = (c.screening || 0) + (c.interviewing || 0) + (c.offer || 0);
  const total = Object.values(c).reduce((a: number, b: any) => a + Number(b), 0) as number;
  const portals = Object.entries(s.portals || {});
  const connected = portals.filter(([, v]) => v === "connected").length;
  const setupHints: { text: string; to: string; cta: string }[] = [];
  if (!connected) setupHints.push({ text: "No portal is connected yet. Log in once and the agent can start searching.", to: "/portals", cta: "Connect a portal" });
  if (!s.gmail?.connected) setupHints.push({ text: "Connect Gmail so outcomes, recruiter threads and follow-ups are tracked automatically.", to: "/settings", cta: "Connect Gmail" });
  if (!s.llm?.openrouter?.key && !s.llm?.anthropic?.configured) setupHints.push({ text: "No model key is configured, so postings cannot be scored and answers cannot be drafted.", to: "/settings", cta: "See settings" });
  const nextSteps = tasks.slice(0, 4);

  return (
    <Stack spacing={3}>
      <PageHeader eyebrow={new Date().toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "long" })} title={greeting(me?.name)}
        subtitle={total ? `${total} postings tracked · ${live} live applications · ${conversations} in conversation.` : "Your agent is ready. Connect a portal, complete your profile, and it takes it from there."} />

      <AgentPulse />

      {s.global_paused && <Alert severity="warning">The operator has paused every user's runs. Nothing will start until the global kill switch is released.</Alert>}
      {setupHints.map((h) => <Alert key={h.to + h.text} severity="info" action={<Button size="small" component={Link} to={h.to}>{h.cta}</Button>}>{h.text}</Alert>)}

      <Grid container spacing={2}>
        <Grid item xs={6} md={3}><Stat label="Applied · 24 h" value={s.applied_last_24h} hint={s.applied_last_24h ? "sent in the last day" : "nothing sent in the last day"} icon={<SendRoundedIcon fontSize="small" />} accent={tokens.signal} onClick={() => nav("/pipeline?status=applied")} /></Grid>
        <Grid item xs={6} md={3}><Stat label="Live pipeline" value={live} hint="applied, screening, interviewing, offer" icon={<TrendingUpRoundedIcon fontSize="small" />} onClick={() => nav("/pipeline?status=applied,incomplete,screening,interviewing,offer")} /></Grid>
        <Grid item xs={6} md={3}><Stat label="In conversation" value={conversations} hint={c.interviewing ? `${c.interviewing} interviewing` : "screening, interviewing, offers"} icon={<ForumRoundedIcon fontSize="small" />} accent={conversations ? tokens.violet : undefined} onClick={() => nav("/pipeline?status=screening,interviewing,offer")} /></Grid>
        <Grid item xs={6} md={3}><Stat label="Needs you" value={tasks.length} hint={tasks.length ? "approvals, logins, questions" : "nothing pending"} icon={<PendingActionsRoundedIcon fontSize="small" />} accent={tasks.length ? tokens.amber : undefined} onClick={() => nav("/tasks")} /></Grid>
      </Grid>

      <Grid container spacing={2}>
        <Grid item xs={12} lg={7}>
          <Panel title="Last two weeks" caption="Postings discovered and applications sent, per day.">
            {stats ? <DailyBars days={stats.days} /> : <SkeletonRows rows={1} height={160} />}
          </Panel>
        </Grid>
        <Grid item xs={12} lg={5}>
          <Panel title="Funnel" caption="How far postings have travelled. Click a stage to open it.">
            {stats ? <HBars rows={[
              { key: "", label: "Discovered", value: stats.funnel.discovered },
              { key: "shortlisted,needs_human,applying", label: "Shortlisted", value: stats.funnel.shortlisted },
              { key: "applied,incomplete,screening,interviewing,offer", label: "Applied", value: stats.funnel.applied },
              { key: "screening,interviewing,offer", label: "Screening", value: stats.funnel.screening },
              { key: "interviewing,offer", label: "Interviewing", value: stats.funnel.interviewing },
              { key: "offer", label: "Offer", value: stats.funnel.offer },
            ]} onClick={(k) => nav(k ? `/pipeline?status=${k}` : "/pipeline")} /> : <SkeletonRows rows={6} height={22} />}
          </Panel>
        </Grid>
      </Grid>

      <Grid container spacing={2}>
        <Grid item xs={12} lg={7}>
          <Panel title="Activity" caption="What the agent, and you, did recently.">
            {activity === null ? <SkeletonRows rows={6} height={40} /> : !activity.length ? (
              <EmptyState title="Nothing yet" body="Activity appears here as soon as the first run discovers postings." />
            ) : (
              <Box sx={{ position: "relative", pl: 2.5, "&:before": { content: '""', position: "absolute", left: 5, top: 8, bottom: 8, width: 2, bgcolor: tokens.line } }}>
                {activity.slice(0, 18).map((e, i) => {
                  const color = e.kind === "run" ? (e.status === "done" ? tokens.signal : e.status === "running" ? tokens.sky : tokens.amber) : e.kind === "email" ? tokens.violet : statusMeta(e.status).color;
                  const clickable = !!e.application_id;
                  return (
                    <Box key={i} onClick={clickable ? () => openApp(e.application_id) : undefined}
                      sx={{ position: "relative", py: 0.75, pr: 1, borderRadius: 1.5, cursor: clickable ? "pointer" : "default", animation: `rise .35s ease ${Math.min(i, 8) * 40}ms both`, "&:hover": clickable ? { bgcolor: tokens.surfaceAlt } : {},
                        "&:before": { content: '""', position: "absolute", left: -20, top: 14, width: 8, height: 8, borderRadius: "50%", bgcolor: color, border: `2px solid ${tokens.surface}`, boxShadow: `0 0 0 1px ${color}` } }}>
                      <Stack direction="row" spacing={1} alignItems="baseline">
                        <Typography variant="body2" sx={{ flex: 1, minWidth: 0 }} noWrap>
                          {e.kind === "run" && <>Run #{e.run_id} <b>{e.status}</b>{e.counts?.applied ? ` · applied ${e.counts.applied}` : ""}{e.counts?.new ? ` · ${e.counts.new} new` : ""}</>}
                          {e.kind === "email" && <>{e.email_kind === "follow_up" ? "Follow-up" : e.email_kind === "manual" ? "Your e-mail" : "Application e-mail"} <b>{e.status.replace("_", " ")}</b> → {e.to}{e.company && ` · ${e.company}`}</>}
                          {e.kind === "status" && <><b>{e.company || "?"}</b> — {e.title} <Box component="span" sx={{ color: statusMeta(e.status).color, fontWeight: 600 }}>{statusMeta(e.status).label.toLowerCase()}</Box>{e.note && <Box component="span" sx={{ color: tokens.ink3 }}> · {e.note}</Box>}</>}
                        </Typography>
                        <TimeAgo iso={e.at} sx={{ flexShrink: 0 }} />
                      </Stack>
                    </Box>
                  );
                })}
              </Box>
            )}
          </Panel>
        </Grid>
        <Grid item xs={12} lg={5}>
          <Stack spacing={2}>
            <Panel title="Next steps" caption={nextSteps.length ? "Things only you can do." : "Nothing is waiting on you."} actions={tasks.length > 4 && <Button size="small" component={Link} to="/tasks">All {tasks.length}</Button>}>
              {nextSteps.length ? (
                <Stack spacing={1}>
                  {nextSteps.map((t) => (
                    <Box key={t.id} onClick={() => nav("/tasks")} sx={{ p: 1.25, border: `1px solid ${tokens.line}`, borderRadius: 2, cursor: "pointer", bgcolor: tokens.surface, display: "flex", gap: 1, alignItems: "center", "&:hover": { borderColor: tokens.lineStrong, transform: "translateX(2px)" }, transition: "all .15s" }}>
                      <Chip size="small" label={t.payload?.email ? (t.payload.email.kind === "follow_up" ? "follow-up" : "e-mail") : t.kind} color={t.kind === "login" || t.kind === "captcha" ? "warning" : "default"} variant="outlined" />
                      <Typography variant="body2" noWrap sx={{ flex: 1 }}>{t.title}</Typography>
                    </Box>
                  ))}
                </Stack>
              ) : (
                <Typography variant="body2" color="text.secondary">The agent is fully autonomous right now. {s.next_run && <>Next run <b>{new Date(s.next_run).toLocaleString(undefined, { weekday: "short", hour: "2-digit", minute: "2-digit" })}</b>.</>}</Typography>
              )}
            </Panel>

            {s.gmail?.needs_reply?.length > 0 && (
              <Panel title="Mail waiting for your reply" caption="The agent only points these out; the reply is yours.">
                <Stack spacing={1}>
                  {s.gmail.needs_reply.map((m: any) => (
                    <Box key={m.id} sx={{ p: 1.25, border: `1px solid ${tokens.line}`, borderRadius: 2, bgcolor: tokens.surface }}>
                      <Stack direction="row" spacing={1} alignItems="center">
                        <StatusChip status={m.bucket === "interview" ? "interviewing" : m.bucket} />
                        <Typography variant="body2" sx={{ flex: 1, fontWeight: 600 }} noWrap>{m.subject}</Typography>
                        <TimeAgo iso={m.received_at} />
                      </Stack>
                      <Typography variant="caption" display="block" sx={{ mt: 0.25 }} noWrap>{m.sender}</Typography>
                      {m.summary && <Typography variant="body2" color="text.secondary" sx={{ mt: 0.5 }}>{m.summary}</Typography>}
                      {m.link && <Button size="small" endIcon={<OpenInNewRoundedIcon />} href={m.link} target="_blank" rel="noreferrer" sx={{ mt: 0.5, ml: -1 }}>Open in Gmail</Button>}
                    </Box>
                  ))}
                </Stack>
              </Panel>
            )}

            <Panel title="Connections" dense>
              <Stack spacing={1}>
                <Stack direction="row" spacing={0.75} flexWrap="wrap" useFlexGap alignItems="center">
                  <Typography variant="caption" sx={{ width: 64 }}>Portals</Typography>
                  {portals.map(([k, v]) => <Tooltip key={k} title={`${sourceLabel(k)}: ${v}`}><Chip size="small" label={sourceLabel(k)} onClick={() => nav("/portals")} sx={{ bgcolor: v === "connected" ? tokens.signalSoft : v === "expired" ? tokens.amberSoft : tokens.surfaceAlt, color: v === "connected" ? tokens.signal : v === "expired" ? tokens.amber : tokens.ink3 }} /></Tooltip>)}
                  {!portals.length && <MLink component={Link} to="/portals" variant="body2">Connect a portal</MLink>}
                </Stack>
                <Stack direction="row" spacing={0.75} alignItems="center">
                  <Typography variant="caption" sx={{ width: 64 }}>Gmail</Typography>
                  <Typography variant="body2">{s.gmail?.connected ? <>{s.gmail.account}{s.gmail.last_sync && <Typography component="span" variant="caption"> · synced {new Date(s.gmail.last_sync).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</Typography>}</> : <MLink component={Link} to="/settings">not connected</MLink>}</Typography>
                </Stack>
                <Stack direction="row" spacing={0.75} alignItems="center">
                  <Typography variant="caption" sx={{ width: 64 }}>Models</Typography>
                  <Typography variant="body2" sx={{ fontFamily: fonts.mono, fontSize: 12 }}>{s.llm?.openrouter?.key ? `free tier · ${s.llm.openrouter.models} models` : "no free-tier key"} · {s.llm?.anthropic?.configured ? s.llm.anthropic.model : "Claude off"}</Typography>
                </Stack>
              </Stack>
            </Panel>
          </Stack>
        </Grid>
      </Grid>

      {upcoming.length > 0 && (
        <Panel title="Upcoming interviews" caption="Read from your mail. Each one has a prep brief on its card.">
          <Stack spacing={1}>
            {upcoming.map((r) => (
              <Box key={r.id} onClick={() => setSel(r)} sx={{ p: 1.25, border: `1px solid ${tokens.line}`, borderRadius: 2, cursor: "pointer", bgcolor: tokens.surface, display: "flex", gap: 2, alignItems: "center", "&:hover": { borderColor: tokens.lineStrong } }}>
                <Box sx={{ textAlign: "center", minWidth: 56, fontFamily: fonts.mono }}>
                  <Typography variant="caption" display="block">{new Date(r.submission.interview.start).toLocaleDateString(undefined, { weekday: "short" })}</Typography>
                  <Typography sx={{ fontWeight: 600, lineHeight: 1 }}>{new Date(r.submission.interview.start).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</Typography>
                </Box>
                <Box sx={{ flex: 1, minWidth: 0 }}>
                  <Typography variant="body2" sx={{ fontWeight: 600 }} noWrap>{r.posting.company} — {r.posting.title}</Typography>
                  <Typography variant="caption" noWrap display="block">{new Date(r.submission.interview.start).toLocaleDateString(undefined, { day: "numeric", month: "short" })}{r.submission.interview.location && ` · ${r.submission.interview.location}`}{r.submission.interview.event_id ? " · on your calendar" : ""}</Typography>
                </Box>
                {r.brief?.likely_questions?.length ? <Chip size="small" label="brief ready" sx={{ bgcolor: tokens.signalSoft, color: tokens.signal }} /> : <Chip size="small" variant="outlined" label="brief pending" />}
                {r.submission.interview.meeting_link && <Button size="small" href={r.submission.interview.meeting_link} target="_blank" rel="noreferrer" onClick={(e) => e.stopPropagation()}>Join</Button>}
              </Box>
            ))}
          </Stack>
        </Panel>
      )}

      {insights && insights.sent > 0 && (
        <Panel title="What's working" caption={insights.enough_data ? `${insights.positive} of ${insights.sent} submitted applications got a reply. Computed from your own outcomes.` : `${insights.sent} submitted so far. Patterns appear after about ten; here is the early picture.`}>
          <Grid container spacing={2}>
            <Grid item xs={12} md={4}>
              <Typography variant="overline" display="block" sx={{ mb: 1 }}>By match score</Typography>
              <HBars rows={insights.bands.map((b: any) => ({ label: b.band, value: b.positive, hint: `${b.positive} replies of ${b.sent} sent` }))} />
              <Typography variant="caption" sx={{ display: "block", mt: 1 }}>replies per band · {insights.bands.map((b: any) => `${b.band}: ${b.sent} sent`).join(" · ")}</Typography>
            </Grid>
            <Grid item xs={12} md={4}>
              <Typography variant="overline" display="block" sx={{ mb: 1 }}>By source</Typography>
              <HBars rows={insights.sources.slice(0, 6).map((s: any) => ({ label: sourceLabel(s.source), value: s.positive, hint: `${s.positive} replies of ${s.sent} sent` }))} />
            </Grid>
            <Grid item xs={12} md={4}>
              <Typography variant="overline" display="block" sx={{ mb: 1 }}>Title words that convert</Typography>
              <Stack direction="row" flexWrap="wrap" useFlexGap spacing={0.75}>
                {insights.title_words.slice(0, 10).map((w: any) => <Tooltip key={w.word} title={`${w.positive} replies of ${w.sent} applications with “${w.word}” in the title`}><Chip size="small" label={`${w.word} ${Math.round(w.rate * 100)}%`} variant="outlined" sx={{ color: w.rate >= (insights.overall_rate || 0) ? tokens.signal : tokens.ink2 }} /></Tooltip>)}
                {!insights.title_words.length && <Typography variant="caption">not enough repeats yet</Typography>}
              </Stack>
            </Grid>
          </Grid>
          {insights.suggestion && (
            <Alert severity="info" sx={{ mt: 2 }} action={<Button size="small" variant="contained" onClick={async () => { try { await post("/api/insights/threshold", { threshold: insights.suggestion.threshold }); toast(`Threshold set to ${insights.suggestion.threshold}`); refresh(); loadExtras(); } catch (e: any) { toast(e.message, "error"); } }}>Use {insights.suggestion.threshold}</Button>}>
              <b>Suggested threshold {insights.suggestion.threshold}:</b> {insights.suggestion.reason}.
            </Alert>
          )}
        </Panel>
      )}

      {stats && (Object.keys(stats.applied_by_source).length > 0 || Object.values(stats.scores).some((v: any) => v > 0)) && (
        <Grid container spacing={2}>
          <Grid item xs={12} md={6}><Panel title="Applications by source"><HBars rows={Object.entries(stats.applied_by_source).sort((a: any, b: any) => b[1] - a[1]).map(([k, v]: any) => ({ label: sourceLabel(k), value: v, key: k }))} /></Panel></Grid>
          <Grid item xs={12} md={6}><Panel title="Match scores" caption="How the agent rated everything it found. It applies above your threshold only."><HBars color={tokens.seriesA} rows={Object.entries(stats.scores).map(([k, v]: any) => ({ label: k, value: v }))} /></Panel></Grid>
        </Grid>
      )}

      <JobPanel app={sel} onClose={() => setSel(null)} onChanged={() => { refresh(); loadExtras(); if (sel) openApp(sel.id); }} />
    </Stack>
  );
}
