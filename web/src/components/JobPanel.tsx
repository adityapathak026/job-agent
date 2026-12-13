import { useEffect, useState } from "react";
import { Alert, Box, Button, Chip, Collapse, Divider, Drawer, IconButton, Link, MenuItem, Select, Stack, Tooltip, Typography } from "@mui/material";
import CloseRoundedIcon from "@mui/icons-material/CloseRounded";
import OpenInNewRoundedIcon from "@mui/icons-material/OpenInNewRounded";
import ExpandMoreRoundedIcon from "@mui/icons-material/ExpandMoreRounded";
import { api, post, token } from "../api";
import { fonts, tokens } from "../theme";
import { KeyValue, ScoreRing, StatusChip, TimeAgo, sourceLabel, statusMeta } from "./ui";
import { useToast } from "./Toast";

const MANUAL = ["applied", "screening", "interviewing", "offer", "rejected", "skipped"];
const CHANNEL: Record<string, string> = { company_site: "company career page", email_manual: "your own e-mail", greenhouse: "Greenhouse board", lever: "Lever board", ashby: "Ashby board" };
const VERDICT: Record<string, "success" | "warning" | "error" | "info" | "default"> = { confirmed: "success", unconfirmed: "warning", needs_human: "warning", failed: "error", dry_run: "info" };

function Evidence({ appId, idx, label }: { appId: number; idx: number; label: string }) {
  const [src, setSrc] = useState("");
  useEffect(() => {
    let url = "";
    fetch(`/api/applications/${appId}/evidence/${idx}`, { headers: { Authorization: `Bearer ${token()}` } })
      .then((r) => (r.ok ? r.blob() : Promise.reject())).then((b) => { url = URL.createObjectURL(b); setSrc(url); }).catch(() => {});
    return () => { if (url) URL.revokeObjectURL(url); };
  }, [appId, idx]);
  if (!src) return null;
  return (
    <Box sx={{ width: 220 }}>
      <Typography variant="caption">{label}</Typography>
      <a href={src} target="_blank" rel="noreferrer"><img src={src} alt={label} style={{ width: "100%", border: `1px solid ${tokens.line}`, borderRadius: 8, display: "block" }} /></a>
    </Box>
  );
}

function Section({ title, children, defaultOpen = true, count }: { title: string; children: React.ReactNode; defaultOpen?: boolean; count?: number }) {
  const [open, setOpen] = useState(defaultOpen);
  return (
    <Box>
      <Stack direction="row" alignItems="center" spacing={1} onClick={() => setOpen((o) => !o)} sx={{ cursor: "pointer", py: 1, userSelect: "none" }}>
        <Typography variant="subtitle2" sx={{ flex: 1 }}>{title}{count !== undefined && <Typography component="span" variant="caption" sx={{ ml: 1 }}>{count}</Typography>}</Typography>
        <ExpandMoreRoundedIcon fontSize="small" sx={{ color: tokens.ink3, transform: open ? "rotate(180deg)" : "none", transition: "transform .2s" }} />
      </Stack>
      <Collapse in={open}><Box sx={{ pb: 1.5 }}>{children}</Box></Collapse>
    </Box>
  );
}

/** Right-hand detail panel for one application. Everything actionable about it lives here:
 *  pending approvals, manual status, the audit trail of what was submitted, e-mails, history. */
export default function JobPanel({ app, onClose, onChanged }: { app: any | null; onClose: () => void; onChanged: () => void }) {
  const toast = useToast();
  const [emails, setEmails] = useState<any[]>([]);
  const [tasks, setTasks] = useState<any[]>([]);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (!app) return;
    api(`/api/emails?application_id=${app.id}`).then(setEmails).catch(() => setEmails([]));
    api("/api/tasks").then((t) => setTasks(t.filter((x: any) => x.application_id === app.id))).catch(() => setTasks([]));
  }, [app?.id, app?.updated_at]);
  if (!app) return null;
  const p = app.posting, s = app.submission || {};
  const act = async (fn: () => Promise<any>, ok: string) => { setBusy(true); try { await fn(); toast(ok); onChanged(); } catch (e: any) { toast(e.message, "error"); } finally { setBusy(false); } };
  const stage = (path: string) => (path.match(/-([a-z-]+)\.png$/)?.[1] || "evidence").replace(/-/g, " ");
  const evidenceIdx = (path: string) => (app.evidence || []).indexOf(path);

  return (
    <Drawer anchor="right" open={!!app} onClose={onClose} PaperProps={{ sx: { width: { xs: "100%", sm: 560 }, bgcolor: tokens.paper } }}>
      <Box sx={{ p: 2.5, borderBottom: `1px solid ${tokens.line}`, bgcolor: tokens.surface, position: "sticky", top: 0, zIndex: 1 }}>
        <Stack direction="row" spacing={2} alignItems="flex-start">
          <ScoreRing score={app.score} size={48} why={app.why} breakdown={app.breakdown} />
          <Box sx={{ flex: 1, minWidth: 0 }}>
            <Typography variant="h5" sx={{ lineHeight: 1.2 }}>{p.title || "(untitled posting)"}</Typography>
            <Typography variant="body2" color="text.secondary">{p.company || "Unknown company"}{p.location && ` · ${p.location}`}</Typography>
            <Stack direction="row" spacing={0.75} sx={{ mt: 1 }} flexWrap="wrap" useFlexGap>
              <StatusChip status={app.status} />
              <Chip size="small" variant="outlined" label={sourceLabel(p.source)} />
              {p.easy_apply && <Chip size="small" variant="outlined" label="Easy Apply" />}
              {p.salary && <Chip size="small" variant="outlined" label={p.salary} />}
              {p.experience && <Chip size="small" variant="outlined" label={p.experience} />}
            </Stack>
          </Box>
          <IconButton onClick={onClose} aria-label="close"><CloseRoundedIcon /></IconButton>
        </Stack>
        <Stack direction="row" spacing={1} sx={{ mt: 2 }} flexWrap="wrap" useFlexGap alignItems="center">
          <Button size="small" variant="outlined" endIcon={<OpenInNewRoundedIcon />} href={p.url} target="_blank" rel="noreferrer">{p.source === "email" ? "Open in Gmail" : "Open posting"}</Button>
          {p.apply_url && p.apply_url !== p.url && <Button size="small" variant="outlined" endIcon={<OpenInNewRoundedIcon />} href={p.apply_url} target="_blank" rel="noreferrer">Apply link</Button>}
          <Box sx={{ flex: 1 }} />
          <Select size="small" value="" displayEmpty disabled={busy} onChange={(e) => act(() => post(`/api/applications/${app.id}/status`, { status: e.target.value }), `Marked ${statusMeta(String(e.target.value)).label.toLowerCase()}`)} sx={{ minWidth: 170 }}>
            <MenuItem value="" disabled>Set status manually…</MenuItem>
            {MANUAL.map((st) => <MenuItem key={st} value={st}>{statusMeta(st).label}</MenuItem>)}
          </Select>
        </Stack>
      </Box>

      <Box sx={{ p: 2.5 }}>
        {tasks.map((t) => {
          const e = (t.payload || {}).email;
          const manual = t.title.toLowerCase().includes("manual");
          return (
            <Alert key={t.id} severity="warning" sx={{ mb: 2 }} action={
              <Stack direction="row" spacing={0.5}>
                {t.kind === "review" && !manual && <Button size="small" variant="contained" disabled={busy} onClick={() => act(() => post(`/api/tasks/${t.id}/resolve`, { approve: true }), e ? "E-mail sent" : "Approved for the next run")}>{e ? "Send" : "Approve"}</Button>}
                {t.kind === "review" && manual && <Button size="small" variant="contained" disabled={busy} onClick={() => act(() => post(`/api/tasks/${t.id}/resolve`, { done: true }), "Marked as applied")}>I applied</Button>}
                <Button size="small" disabled={busy} onClick={() => act(() => post(`/api/tasks/${t.id}/resolve`, { approve: false }), "Skipped")}>Skip</Button>
              </Stack>}>
              <b>{t.title}</b>
              {e && <Typography variant="body2" component="pre" sx={{ whiteSpace: "pre-wrap", fontFamily: "inherit", m: 0, mt: 0.5, maxHeight: 140, overflow: "auto" }}>{e.body}</Typography>}
              {t.kind === "question" && <Typography variant="body2" sx={{ mt: 0.5 }}>Answer this on the <Link href="/tasks">Needs you</Link> page.</Typography>}
            </Alert>
          );
        })}

        {(app.why || (app.breakdown && Object.keys(app.breakdown).length > 0)) && (
          <Section title="Why this match">
            {app.why && <Typography variant="body2">{app.why}</Typography>}
            {app.breakdown && Object.keys(app.breakdown).length > 0 && (
              <Stack spacing={0.75} sx={{ mt: 1.5 }}>
                {Object.entries(app.breakdown).map(([k, v]) => {
                  const n = typeof v === "number" ? v : Number(v); const ok = !isNaN(n);
                  return (
                    <Box key={k} sx={{ display: "grid", gridTemplateColumns: "120px 1fr 36px", alignItems: "center", gap: 1 }}>
                      <Typography variant="caption" sx={{ textTransform: "capitalize" }}>{k.replace(/_/g, " ")}</Typography>
                      <Box sx={{ height: 6, bgcolor: tokens.surfaceAlt, borderRadius: 999, border: `1px solid ${tokens.line}`, overflow: "hidden" }}>{ok && <Box sx={{ width: `${Math.min(100, Math.max(0, n <= 1 ? n * 100 : n))}%`, height: "100%", bgcolor: tokens.sky }} />}</Box>
                      <Typography variant="caption" sx={{ fontFamily: fonts.mono, textAlign: "right" }}>{String(v)}</Typography>
                    </Box>
                  );
                })}
              </Stack>
            )}
          </Section>
        )}

        {(s.channel || emails.length > 0) && (
          <Section title="What was submitted">
            <Stack direction="row" spacing={0.75} flexWrap="wrap" useFlexGap sx={{ mb: 1.5 }}>
              {s.verdict && <Chip size="small" label={s.verdict.replace("_", " ")} color={VERDICT[s.verdict] || "default"} />}
              {s.channel && <Chip size="small" variant="outlined" label={`via ${CHANNEL[s.channel] || sourceLabel(s.channel)}`} />}
              {s.mode && <Chip size="small" variant="outlined" label={s.mode.replace("_", " ")} />}
            </Stack>
            {s.verdict === "confirmed" && <Alert severity="success" sx={{ mb: 1.5 }}>Submission acknowledged{s.confirmation ? `: “${s.confirmation}”` : s.reason ? `: ${s.reason}` : "."}</Alert>}
            {s.verdict === "unconfirmed" && <Alert severity="warning" sx={{ mb: 1.5 }}>Submit was clicked but no acknowledgement text appeared. Check the after-submit screenshot and the portal's applied list.</Alert>}
            {s.follow_up?.status === "replied" && <Alert severity="info" sx={{ mb: 1.5 }}>{s.follow_up.to} replied. No follow-up was sent.</Alert>}
            <KeyValue items={[
              ["When", s.at ? new Date(s.at).toLocaleString() : null],
              ["Where", s.url ? <Link href={s.url} target="_blank" rel="noreferrer" sx={{ wordBreak: "break-all" }}>{s.url}</Link> : null],
              ["Résumé", s.resume],
              ["Note", s.verdict !== "confirmed" ? s.reason : null],
            ]} />
            {s.answers && Object.keys(s.answers).length > 0 && (
              <Box sx={{ mt: 1.5 }}><Typography variant="caption">Answers typed into the form</Typography>
                {Object.entries(s.answers).map(([k, v]) => <Typography key={k} variant="body2">• {k}: <b>{String(v)}</b></Typography>)}
              </Box>
            )}
            {(s.blocks?.length > 0 || s.warns?.length > 0) && <Typography variant="body2" sx={{ mt: 1, color: tokens.amber }}>{[...(s.blocks || []), ...(s.warns || [])].join(" · ")}</Typography>}
            {s.evidence?.length > 0 && (
              <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap sx={{ mt: 1.5 }}>
                {s.evidence.map((e: string) => evidenceIdx(e) >= 0 && <Evidence key={e} appId={app.id} idx={evidenceIdx(e)} label={stage(e)} />)}
              </Stack>
            )}
            {emails.map((m) => (
              <Box key={m.id} sx={{ mt: 1.5, p: 1.5, border: `1px solid ${tokens.line}`, borderRadius: 2, bgcolor: tokens.surface }}>
                <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap" useFlexGap>
                  <Typography variant="subtitle2">{m.kind === "follow_up" ? "Follow-up" : m.kind === "manual" ? "Your own e-mail" : "Application e-mail"} → {m.to}</Typography>
                  <Chip size="small" label={m.status.replace("_", " ")} color={m.status === "sent" ? "success" : m.status === "failed" ? "error" : "default"} />
                  <TimeAgo iso={m.sent_at || m.created_at} />
                </Stack>
                {m.error && <Typography variant="body2" color="error.main">{m.error}</Typography>}
                <Typography variant="body2" sx={{ mt: 0.5 }}><b>{m.subject}</b></Typography>
                <Typography variant="body2" component="pre" sx={{ whiteSpace: "pre-wrap", fontFamily: "inherit", m: 0, mt: 0.5, maxHeight: 160, overflow: "auto", color: tokens.ink2 }}>{m.body}</Typography>
              </Box>
            ))}
          </Section>
        )}

        <Section title="Timeline" count={(app.history || []).length} defaultOpen={!s.channel}>
          <Box sx={{ position: "relative", pl: 2.5, "&:before": { content: '""', position: "absolute", left: 5, top: 6, bottom: 6, width: 2, bgcolor: tokens.line } }}>
            {[...(app.history || [])].reverse().map((h: any, i: number) => {
              const m = statusMeta(h.status);
              return (
                <Box key={i} sx={{ position: "relative", pb: 1.5, "&:before": { content: '""', position: "absolute", left: -20, top: 5, width: 8, height: 8, borderRadius: "50%", bgcolor: m.color, border: `2px solid ${tokens.paper}` } }}>
                  <Stack direction="row" spacing={1} alignItems="baseline"><Typography variant="body2" sx={{ fontWeight: 600, color: m.color }}>{m.label}</Typography><TimeAgo iso={h.at} /></Stack>
                  {h.note && <Typography variant="body2" color="text.secondary">{h.note}</Typography>}
                </Box>
              );
            })}
          </Box>
        </Section>

        {app.contact_emails?.length > 0 && <><Divider sx={{ my: 1 }} /><Typography variant="caption">Recruiter address in the posting: {app.contact_emails.join(", ")}</Typography></>}

        {p.description && (
          <Section title="Job description" defaultOpen={false}>
            <Typography variant="body2" sx={{ whiteSpace: "pre-wrap", maxHeight: 360, overflow: "auto", color: tokens.ink2 }}>{p.description}</Typography>
          </Section>
        )}
        {app.notes && <Tooltip title="Internal notes the agent kept"><Typography variant="caption" sx={{ display: "block", mt: 2, fontFamily: fonts.mono, opacity: 0.8 }}>{app.notes}</Typography></Tooltip>}
      </Box>
    </Drawer>
  );
}
