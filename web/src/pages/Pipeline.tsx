import { useEffect, useState } from "react";
import { Alert, Box, Chip, Dialog, DialogContent, DialogTitle, Link, MenuItem, Select, Stack, Table, TableBody, TableCell, TableHead, TableRow, TextField, Typography } from "@mui/material";
import { api, post, STATUS_COLORS, token } from "../api";

const STATUSES = ["", "shortlisted", "needs_human", "applied", "incomplete", "screening", "interviewing", "offer", "rejected", "skipped", "expired", "discovered"];
const MANUAL = ["applied", "screening", "interviewing", "offer", "rejected", "skipped"];
const VERDICT: Record<string, "success" | "warning" | "error" | "default" | "info"> = {
  confirmed: "success", unconfirmed: "warning", needs_human: "warning", failed: "error", skipped: "default", dry_run: "info", expired: "default",
};
const CHANNEL: Record<string, string> = { company_site: "company career page", greenhouse: "Greenhouse board", lever: "Lever board", ashby: "Ashby board" };

/** Evidence screenshots need the bearer token, so they are fetched and shown as blobs. */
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
    <Box sx={{ width: 300 }}>
      <Typography variant="caption" color="text.secondary">{label}</Typography>
      <a href={src} target="_blank" rel="noreferrer"><img src={src} alt={label} style={{ width: "100%", border: "1px solid #ddd", borderRadius: 4 }} /></a>
    </Box>
  );
}

function Submission({ app }: { app: any }) {
  const s = app.submission || {};
  const [emails, setEmails] = useState<any[]>([]);
  useEffect(() => { api(`/api/emails?application_id=${app.id}`).then(setEmails).catch(() => setEmails([])); }, [app.id]);
  if (!s.channel && !emails.length) return null;
  const stage = (path: string) => (path.match(/-(before-submit|after-submit|captcha|needs-human|no-form|stuck|sdui-stall|[a-z-]+)\.png$/)?.[1] || "evidence").replace(/-/g, " ");
  const evidenceIdx = (path: string) => (app.evidence || []).indexOf(path);
  return (
    <Box sx={{ border: "1px solid", borderColor: "divider", borderRadius: 1, p: 1.5 }}>
      <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap" useFlexGap sx={{ mb: 1 }}>
        <Typography variant="subtitle2" sx={{ flex: 1 }}>Submission summary</Typography>
        {s.verdict && <Chip size="small" label={s.verdict.replace("_", " ")} color={VERDICT[s.verdict] || "default"} />}
        {s.channel && <Chip size="small" variant="outlined" label={`via ${CHANNEL[s.channel] || s.channel}`} />}
        {s.mode && <Chip size="small" variant="outlined" label={s.mode.replace("_", " ")} />}
      </Stack>
      {s.verdict === "confirmed" && <Alert severity="success" sx={{ mb: 1 }}>The page confirmed the submission{s.confirmation ? `: “${s.confirmation}”` : "."}</Alert>}
      {s.verdict === "unconfirmed" && <Alert severity="warning" sx={{ mb: 1 }}>Submit was clicked but no confirmation text was seen. Check the after-submit screenshot and the portal's applied list.</Alert>}
      {s.follow_up?.status === "replied" && <Alert severity="info" sx={{ mb: 1 }}>{s.follow_up.to} has replied, so no follow-up was sent. Run a mail sync to classify the reply.</Alert>}
      {s.channel && (
        <Typography variant="body2">
          {s.at && <>{new Date(s.at).toLocaleString()} · </>}
          <Link href={s.url} target="_blank" rel="noreferrer">{s.url}</Link>
          {s.resume && <> · résumé <b>{s.resume}</b></>}
        </Typography>
      )}
      {s.reason && s.verdict !== "confirmed" && <Typography variant="body2" color="text.secondary">{s.reason}</Typography>}
      {s.answers && Object.keys(s.answers).length > 0 && (
        <Box sx={{ mt: 1 }}><Typography variant="caption" color="text.secondary">Answers submitted</Typography>
          {Object.entries(s.answers).map(([k, v]) => <Typography key={k} variant="body2">• {k}: <b>{String(v)}</b></Typography>)}
        </Box>
      )}
      {(s.blocks?.length > 0 || s.warns?.length > 0) && (
        <Typography variant="body2" color="warning.main" sx={{ mt: 1 }}>{[...(s.blocks || []), ...(s.warns || [])].join(" · ")}</Typography>
      )}
      {s.evidence?.length > 0 && (
        <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap sx={{ mt: 1 }}>
          {s.evidence.map((e: string) => evidenceIdx(e) >= 0 && <Evidence key={e} appId={app.id} idx={evidenceIdx(e)} label={stage(e)} />)}
        </Stack>
      )}
      {emails.map((m) => (
        <Box key={m.id} sx={{ mt: 1.5, pt: 1, borderTop: "1px dashed", borderColor: "divider" }}>
          <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap" useFlexGap>
            <Typography variant="subtitle2">{m.kind === "follow_up" ? "Follow-up" : m.kind === "manual" ? "Your own e-mail" : "E-mail"} to {m.to}</Typography>
            <Chip size="small" label={m.status.replace("_", " ")} color={m.status === "sent" ? "success" : m.status === "failed" ? "error" : "default"} />
            {m.sent_at && <Typography variant="caption" color="text.secondary">{new Date(m.sent_at).toLocaleString()}</Typography>}
            {m.resume && <Typography variant="caption" color="text.secondary">· attached {m.resume}</Typography>}
          </Stack>
          {m.error && <Typography variant="body2" color="error.main">{m.error}</Typography>}
          <Typography variant="body2"><b>Subject:</b> {m.subject}</Typography>
          <Typography variant="body2" component="pre" sx={{ whiteSpace: "pre-wrap", fontFamily: "inherit", m: 0, maxHeight: 200, overflow: "auto", bgcolor: "#f5f6f8", p: 1, borderRadius: 1 }}>{m.body}</Typography>
        </Box>
      ))}
    </Box>
  );
}

export default function Pipeline() {
  const [rows, setRows] = useState<any[]>([]);
  const [status, setStatus] = useState("");
  const [q, setQ] = useState("");
  const [sel, setSel] = useState<any>(null);
  const load = () => api(`/api/applications?limit=400${status ? `&status=${status}` : ""}${q ? `&q=${encodeURIComponent(q)}` : ""}`).then(setRows);
  useEffect(() => { load(); }, [status, q]);

  return (
    <Stack spacing={2}>
      <Stack direction="row" spacing={2} alignItems="center">
        <Typography variant="h5" fontWeight={700} sx={{ flex: 1 }}>Pipeline</Typography>
        <TextField size="small" placeholder="search company / title" value={q} onChange={(e) => setQ(e.target.value)} />
        <Select size="small" value={status} onChange={(e) => setStatus(e.target.value)} displayEmpty>
          {STATUSES.map((s) => <MenuItem key={s} value={s}>{s || "all statuses"}</MenuItem>)}
        </Select>
      </Stack>
      <Table size="small">
        <TableHead><TableRow><TableCell>Status</TableCell><TableCell>Score</TableCell><TableCell>Company</TableCell><TableCell>Title</TableCell><TableCell>Source</TableCell><TableCell>Submitted via</TableCell><TableCell>Updated</TableCell></TableRow></TableHead>
        <TableBody>
          {rows.map((r) => (
            <TableRow key={r.id} hover sx={{ cursor: "pointer" }} onClick={() => setSel(r)}>
              <TableCell><Chip size="small" label={r.status} color={STATUS_COLORS[r.status] || "default"} /></TableCell>
              <TableCell>{r.score ?? "—"}</TableCell>
              <TableCell>{r.posting.company}</TableCell>
              <TableCell>{r.posting.title}</TableCell>
              <TableCell>{r.posting.source}</TableCell>
              <TableCell>
                {r.submission?.channel && <Chip size="small" variant="outlined" label={CHANNEL[r.submission.channel] || r.submission.channel} color={VERDICT[r.submission.verdict] || "default"} />}
                {r.submission?.email && <Chip size="small" variant="outlined" sx={{ ml: 0.5 }} label={`✉ ${r.submission.email.status.replace("_", " ")}`} color={r.submission.email.status === "sent" ? "success" : "default"} />}
              </TableCell>
              <TableCell>{new Date(r.updated_at).toLocaleDateString()}</TableCell>
            </TableRow>
          ))}
          {!rows.length && <TableRow><TableCell colSpan={7}><Typography color="text.secondary">No applications match.</Typography></TableCell></TableRow>}
        </TableBody>
      </Table>

      <Dialog open={!!sel} onClose={() => setSel(null)} maxWidth="md" fullWidth>
        {sel && (<>
          <DialogTitle>{sel.posting.company} — {sel.posting.title}</DialogTitle>
          <DialogContent>
            <Stack spacing={2}>
              <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap" useFlexGap>
                <Chip label={sel.status} color={STATUS_COLORS[sel.status]} />
                <Chip variant="outlined" label={`score ${sel.score ?? "—"}`} />
                <Chip variant="outlined" label={sel.posting.source} />
                <Link href={sel.posting.url} target="_blank" rel="noreferrer">open posting</Link>
                {sel.posting.apply_url && sel.posting.apply_url !== sel.posting.url && <Link href={sel.posting.apply_url} target="_blank" rel="noreferrer">apply link</Link>}
                {sel.contact_emails?.length > 0 && <Typography variant="body2" color="text.secondary">recruiter: {sel.contact_emails.join(", ")}</Typography>}
                <Box sx={{ flex: 1 }} />
                <Select size="small" value="" displayEmpty onChange={async (e) => { await post(`/api/applications/${sel.id}/status`, { status: e.target.value }); setSel(null); load(); }}>
                  <MenuItem value="" disabled>set status manually…</MenuItem>
                  {MANUAL.map((s) => <MenuItem key={s} value={s}>{s}</MenuItem>)}
                </Select>
              </Stack>
              <Submission app={sel} />
              {sel.why && <Typography variant="body2"><b>Why this score:</b> {sel.why}</Typography>}
              {sel.breakdown && Object.keys(sel.breakdown).length > 0 && (
                <Typography variant="caption" color="text.secondary">{Object.entries(sel.breakdown).map(([k, v]) => `${k} ${v}`).join(" · ")}</Typography>
              )}
              {sel.notes && <Typography variant="body2" color="text.secondary">{sel.notes}</Typography>}
              <Box><Typography variant="subtitle2">History</Typography>
                {(sel.history || []).map((h: any, i: number) => <Typography key={i} variant="body2">{h.at?.slice(0, 16)} · {h.status} {h.note && `— ${h.note}`}</Typography>)}
              </Box>
              {sel.posting.description && <Box><Typography variant="subtitle2">Description</Typography><Typography variant="body2" sx={{ whiteSpace: "pre-wrap", maxHeight: 240, overflow: "auto" }}>{sel.posting.description}</Typography></Box>}
            </Stack>
          </DialogContent>
        </>)}
      </Dialog>
    </Stack>
  );
}
