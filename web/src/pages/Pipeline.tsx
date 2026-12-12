import { useEffect, useState } from "react";
import { Box, Chip, Dialog, DialogContent, DialogTitle, Link, MenuItem, Select, Stack, Table, TableBody, TableCell, TableHead, TableRow, TextField, Typography, Button } from "@mui/material";
import { api, post, STATUS_COLORS } from "../api";

const STATUSES = ["", "shortlisted", "needs_human", "applied", "incomplete", "screening", "interviewing", "offer", "rejected", "skipped", "expired", "discovered"];
const MANUAL = ["applied", "screening", "interviewing", "offer", "rejected", "skipped"];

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
        <TableHead><TableRow><TableCell>Status</TableCell><TableCell>Score</TableCell><TableCell>Company</TableCell><TableCell>Title</TableCell><TableCell>Source</TableCell><TableCell>Updated</TableCell></TableRow></TableHead>
        <TableBody>
          {rows.map((r) => (
            <TableRow key={r.id} hover sx={{ cursor: "pointer" }} onClick={() => setSel(r)}>
              <TableCell><Chip size="small" label={r.status} color={STATUS_COLORS[r.status] || "default"} /></TableCell>
              <TableCell>{r.score ?? "—"}</TableCell>
              <TableCell>{r.posting.company}</TableCell>
              <TableCell>{r.posting.title}</TableCell>
              <TableCell>{r.posting.source}</TableCell>
              <TableCell>{new Date(r.updated_at).toLocaleDateString()}</TableCell>
            </TableRow>
          ))}
          {!rows.length && <TableRow><TableCell colSpan={6}><Typography color="text.secondary">No applications match.</Typography></TableCell></TableRow>}
        </TableBody>
      </Table>

      <Dialog open={!!sel} onClose={() => setSel(null)} maxWidth="md" fullWidth>
        {sel && (<>
          <DialogTitle>{sel.posting.company} — {sel.posting.title}</DialogTitle>
          <DialogContent>
            <Stack spacing={2}>
              <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap">
                <Chip label={sel.status} color={STATUS_COLORS[sel.status]} />
                <Chip variant="outlined" label={`score ${sel.score ?? "—"}`} />
                <Chip variant="outlined" label={sel.posting.source} />
                <Link href={sel.posting.url} target="_blank" rel="noreferrer">open posting</Link>
                {sel.posting.apply_url && <Link href={sel.posting.apply_url} target="_blank" rel="noreferrer">apply link</Link>}
                <Box sx={{ flex: 1 }} />
                <Select size="small" value="" displayEmpty onChange={async (e) => { await post(`/api/applications/${sel.id}/status`, { status: e.target.value }); setSel(null); load(); }}>
                  <MenuItem value="" disabled>set status manually…</MenuItem>
                  {MANUAL.map((s) => <MenuItem key={s} value={s}>{s}</MenuItem>)}
                </Select>
              </Stack>
              {sel.why && <Typography variant="body2"><b>Why this score:</b> {sel.why}</Typography>}
              {sel.breakdown && Object.keys(sel.breakdown).length > 0 && (
                <Typography variant="caption" color="text.secondary">{Object.entries(sel.breakdown).map(([k, v]) => `${k} ${v}`).join(" · ")}</Typography>
              )}
              {sel.notes && <Typography variant="body2" color="text.secondary">{sel.notes}</Typography>}
              {Object.keys(sel.answers || {}).filter((k) => !k.startsWith("_")).length > 0 && (
                <Box><Typography variant="subtitle2">Answers given</Typography>
                  {Object.entries(sel.answers).filter(([k]) => !k.startsWith("_")).map(([k, v]) => <Typography key={k} variant="body2">• {k}: <b>{String(v)}</b></Typography>)}
                </Box>
              )}
              {sel.evidence?.length > 0 && (
                <Box><Typography variant="subtitle2">Evidence</Typography>
                  <Stack direction="row" spacing={1} flexWrap="wrap">
                    {sel.evidence.map((_: string, i: number) => <Button key={i} size="small" variant="outlined" href={`/api/applications/${sel.id}/evidence/${i}?token=`} onClick={async (e) => { e.preventDefault(); const r = await fetch(`/api/applications/${sel.id}/evidence/${i}`, { headers: { Authorization: `Bearer ${localStorage.getItem("job-agent-token")}` } }); window.open(URL.createObjectURL(await r.blob())); }}>screenshot {i + 1}</Button>)}
                  </Stack>
                </Box>
              )}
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
