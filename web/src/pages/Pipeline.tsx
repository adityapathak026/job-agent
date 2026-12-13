import { useEffect, useMemo, useState } from "react";
import { Box, Button, Chip, IconButton, InputAdornment, MenuItem, Select, Stack, Table, TableBody, TableCell, TableHead, TableRow, TextField, ToggleButton, ToggleButtonGroup, Tooltip, Typography } from "@mui/material";
import { useSearchParams } from "react-router-dom";
import SearchRoundedIcon from "@mui/icons-material/SearchRounded";
import TableRowsRoundedIcon from "@mui/icons-material/TableRowsRounded";
import ViewKanbanRoundedIcon from "@mui/icons-material/ViewKanbanRounded";
import CloseRoundedIcon from "@mui/icons-material/CloseRounded";
import WorkOutlineRoundedIcon from "@mui/icons-material/WorkOutlineRounded";
import { api, post } from "../api";
import { useToast } from "../components/Toast";
import { fonts, mix, tokens } from "../theme";
import { useApp } from "../components/AppContext";
import JobPanel from "../components/JobPanel";
import { EmptyState, PageHeader, ScoreRing, SkeletonRows, STATUS_META, StatusChip, TimeAgo, sourceLabel, statusMeta } from "../components/ui";

const FILTERS: { key: string; label: string; statuses: string[] }[] = [
  { key: "all", label: "All", statuses: [] },
  { key: "queue", label: "Queue", statuses: ["shortlisted", "applying", "needs_human"] },
  { key: "applied", label: "Applied", statuses: ["applied", "incomplete"] },
  { key: "conversation", label: "In conversation", statuses: ["screening", "interviewing", "offer"] },
  { key: "closed", label: "Closed", statuses: ["rejected", "skipped", "expired"] },
  { key: "discovered", label: "Unscored", statuses: ["discovered"] },
];
const COLUMNS: { key: string; label: string; statuses: string[]; hint: string; dropTo: (prev: string) => string }[] = [
  { key: "queue", label: "Queue", statuses: ["shortlisted", "applying", "needs_human"], hint: "Scored above threshold, waiting to be submitted", dropTo: () => "shortlisted" },
  { key: "applied", label: "Applied", statuses: ["applied", "incomplete"], hint: "Submitted; waiting on the employer", dropTo: () => "applied" },
  { key: "screening", label: "Screening", statuses: ["screening"], hint: "Recruiter screen or assessment", dropTo: () => "screening" },
  { key: "interviewing", label: "Interviewing", statuses: ["interviewing"], hint: "Interview rounds", dropTo: () => "interviewing" },
  { key: "offer", label: "Offer", statuses: ["offer"], hint: "Offer stage", dropTo: () => "offer" },
  // Dragging to Closed means "rejected" once something went out, "skipped" if it never did.
  { key: "closed", label: "Closed", statuses: ["rejected", "skipped", "expired"], hint: "Rejected, skipped or expired. Drop here to close a card", dropTo: (prev) => (["applied", "incomplete", "screening", "interviewing", "offer"].includes(prev) ? "rejected" : "skipped") },
];
type Sort = "updated" | "score" | "company";
const SUBMITTED: Record<string, string> = { company_site: "career page", email_manual: "your e-mail" };

export default function Pipeline() {
  const [params, setParams] = useSearchParams();
  const { refresh } = useApp();
  const toast = useToast();
  const [dragId, setDragId] = useState<number | null>(null);
  const [over, setOver] = useState<string | null>(null);
  const [rows, setRows] = useState<any[] | null>(null);
  const [q, setQ] = useState(params.get("q") || "");
  const [sort, setSort] = useState<Sort>("updated");
  const [source, setSource] = useState("");
  const [view, setView] = useState<"table" | "board">((localStorage.getItem("pipeline-view") as any) || "table");
  const [sel, setSel] = useState<any>(null);
  const statusParam = params.get("status") || "";
  const filter = FILTERS.find((f) => f.statuses.join(",") === statusParam) || (statusParam ? { key: "custom", label: statusParam.split(",").map((s) => statusMeta(s).label).join(" + "), statuses: statusParam.split(",") } : FILTERS[0]);

  const load = async () => { const rs = await api("/api/applications?limit=1000"); setRows(rs); const open = Number(params.get("open") || 0); if (open && !sel) { const r = rs.find((x: any) => x.id === open); if (r) setSel(r); } };
  useEffect(() => { load(); }, []);
  useEffect(() => { localStorage.setItem("pipeline-view", view); }, [view]);

  const sources = useMemo(() => Array.from(new Set((rows || []).map((r) => r.posting.source))).sort(), [rows]);
  const visible = useMemo(() => {
    let out = rows || [];
    if (filter.statuses.length) out = out.filter((r) => filter.statuses.includes(r.status));
    if (source) out = out.filter((r) => r.posting.source === source);
    if (q.trim()) { const needle = q.toLowerCase(); out = out.filter((r) => `${r.posting.company} ${r.posting.title} ${r.posting.location}`.toLowerCase().includes(needle)); }
    const by: Record<Sort, (a: any, b: any) => number> = {
      updated: (a, b) => new Date(b.updated_at).getTime() - new Date(a.updated_at).getTime(),
      score: (a, b) => (b.score ?? -1) - (a.score ?? -1),
      company: (a, b) => (a.posting.company || "").localeCompare(b.posting.company || ""),
    };
    return [...out].sort(by[sort]);
  }, [rows, filter.statuses.join(","), source, q, sort]);
  const counts = useMemo(() => { const m: Record<string, number> = {}; for (const r of rows || []) m[r.status] = (m[r.status] || 0) + 1; return m; }, [rows]);
  const countFor = (statuses: string[]) => statuses.length ? statuses.reduce((n, s) => n + (counts[s] || 0), 0) : (rows || []).length;
  const setFilter = (statuses: string[]) => { const n = new URLSearchParams(params); if (statuses.length) n.set("status", statuses.join(",")); else n.delete("status"); setParams(n, { replace: true }); };
  /** Drop handler: optimistic move, real status update, revert with the server's reason on refusal. */
  const setStatus = async (id: number, next: string, prev: string, note: string, undoable: boolean) => {
    const r = (rows || []).find((x) => x.id === id);
    setRows((rs) => (rs || []).map((x) => (x.id === id ? { ...x, status: next } : x)));
    try {
      const updated = await post(`/api/applications/${id}/status`, { status: next, note });
      setRows((rs) => (rs || []).map((x) => (x.id === id ? updated : x)));
      toast(`${r?.posting.company || "Posting"} → ${statusMeta(next).label}`, "success",
        undoable ? { label: "Undo", onClick: () => setStatus(id, prev, next, "undo of board move", false) } : undefined);
      refresh();
    } catch (e: any) {
      setRows((rs) => (rs || []).map((x) => (x.id === id ? { ...x, status: prev } : x)));
      toast(e.message, "error");
    }
  };
  /** Drop handler: optimistic move, real status update, one-click Undo in the toast. */
  const moveTo = (id: number, col: typeof COLUMNS[number]) => {
    const r = (rows || []).find((x) => x.id === id);
    if (!r || col.statuses.includes(r.status)) return;
    setStatus(id, col.dropTo(r.status), r.status, "moved on the board", true);
  };
  const onChanged = async () => { await load(); refresh(); if (sel) { const fresh = (await api(`/api/applications?limit=1000`)).find((x: any) => x.id === sel.id); setSel(fresh || null); } };

  const Card = ({ r }: { r: any }) => (
    <Box onClick={() => setSel(r)} draggable onDragStart={(e) => { setDragId(r.id); e.dataTransfer.effectAllowed = "move"; e.dataTransfer.setData("text/plain", String(r.id)); }} onDragEnd={() => { setDragId(null); setOver(null); }}
      sx={{ p: 1.5, bgcolor: tokens.surface, border: `1px solid ${tokens.line}`, borderRadius: 2, cursor: "grab", transition: "all .15s", opacity: dragId === r.id ? 0.45 : 1, "&:active": { cursor: "grabbing" }, "&:hover": { borderColor: tokens.lineStrong, boxShadow: "0 6px 18px rgba(21,23,28,.07)", transform: "translateY(-1px)" } }}>
      <Stack direction="row" spacing={1.25} alignItems="flex-start">
        <ScoreRing score={r.score} size={34} why={r.why} breakdown={r.breakdown} />
        <Box sx={{ flex: 1, minWidth: 0 }}>
          <Typography variant="body2" sx={{ fontWeight: 600, lineHeight: 1.3 }} noWrap title={r.posting.title}>{r.posting.title || "(untitled)"}</Typography>
          <Typography variant="caption" display="block" noWrap>{r.posting.company || "Unknown company"}{r.posting.location && ` · ${r.posting.location}`}</Typography>
        </Box>
      </Stack>
      <Stack direction="row" spacing={0.5} alignItems="center" sx={{ mt: 1 }} flexWrap="wrap" useFlexGap>
        <Chip size="small" variant="outlined" label={sourceLabel(r.posting.source)} sx={{ height: 20 }} />
        {r.status === "needs_human" && <StatusChip status={r.status} />}
        {r.status === "incomplete" && <StatusChip status={r.status} />}
        {r.submission?.email && <Chip size="small" variant="outlined" label={`✉ ${r.submission.email.status.replace("_", " ")}`} sx={{ height: 20 }} />}
        <Box sx={{ flex: 1 }} />
        <TimeAgo iso={r.updated_at} />
      </Stack>
    </Box>
  );

  return (
    <Stack spacing={2.5}>
      <PageHeader title="Pipeline" subtitle={view === "board" ? "Drag a card to another column to change its status by hand; every move has an Undo. Click a card for the full audit trail." : "Every posting the agent has seen, from discovery to outcome. Click any row for the full audit trail and actions."}
        actions={<ToggleButtonGroup size="small" exclusive value={view} onChange={(_, v) => v && setView(v)}>
          <ToggleButton value="table" aria-label="table view"><Tooltip title="Table"><TableRowsRoundedIcon fontSize="small" /></Tooltip></ToggleButton>
          <ToggleButton value="board" aria-label="board view"><Tooltip title="Board"><ViewKanbanRoundedIcon fontSize="small" /></Tooltip></ToggleButton>
        </ToggleButtonGroup>} />

      <Stack direction={{ xs: "column", md: "row" }} spacing={1.5} alignItems={{ md: "center" }}>
        <Stack direction="row" spacing={0.75} flexWrap="wrap" useFlexGap sx={{ flex: 1 }}>
          {FILTERS.map((f) => {
            const active = filter.key === f.key;
            return <Chip key={f.key} label={<span>{f.label} <Box component="span" sx={{ fontFamily: fonts.mono, opacity: 0.7, ml: 0.5 }}>{countFor(f.statuses)}</Box></span>} onClick={() => setFilter(f.statuses)} variant={active ? "filled" : "outlined"} sx={{ bgcolor: active ? tokens.inverse : undefined, color: active ? tokens.inverseText : undefined, "&:hover": { bgcolor: active ? tokens.inverse : tokens.surfaceAlt } }} />;
          })}
          {filter.key === "custom" && <Chip label={filter.label} onDelete={() => setFilter([])} sx={{ bgcolor: tokens.inverse, color: tokens.inverseText, "& .MuiChip-deleteIcon": { color: tokens.inverseText } }} />}
        </Stack>
        <TextField placeholder="Search company, title, location" value={q} onChange={(e) => setQ(e.target.value)} sx={{ minWidth: 260 }}
          InputProps={{ startAdornment: <InputAdornment position="start"><SearchRoundedIcon fontSize="small" /></InputAdornment>, endAdornment: q && <IconButton size="small" onClick={() => setQ("")}><CloseRoundedIcon fontSize="small" /></IconButton> }} />
        <Stack direction="row" spacing={1.5}>
          <Select size="small" value={source} onChange={(e) => setSource(e.target.value)} displayEmpty sx={{ minWidth: 140, flex: 1 }}>
            <MenuItem value="">All sources</MenuItem>
            {sources.map((s) => <MenuItem key={s} value={s}>{sourceLabel(s)}</MenuItem>)}
          </Select>
          <Select size="small" value={sort} onChange={(e) => setSort(e.target.value as Sort)} sx={{ minWidth: 150, flex: 1 }}>
            <MenuItem value="updated">Recently updated</MenuItem>
            <MenuItem value="score">Highest match</MenuItem>
            <MenuItem value="company">Company A–Z</MenuItem>
          </Select>
        </Stack>
      </Stack>

      {rows === null ? <SkeletonRows rows={8} /> : !visible.length ? (
        <EmptyState icon={<WorkOutlineRoundedIcon />} title={rows.length ? "No postings match these filters" : "No postings yet"}
          body={rows.length ? "Try another stage, source or search term." : "Connect a portal and run the agent. Everything it finds shows up here, scored and tracked."}
          action={rows.length ? <Button onClick={() => { setFilter([]); setQ(""); setSource(""); }}>Clear filters</Button> : undefined} />
      ) : view === "table" ? (
        <Box sx={{ border: `1px solid ${tokens.line}`, borderRadius: 3, overflow: "hidden", bgcolor: tokens.surface }}>
          <Table size="small">
            <TableHead><TableRow><TableCell sx={{ width: 64 }}>Match</TableCell><TableCell>Role</TableCell><TableCell>Status</TableCell><TableCell>Source</TableCell><TableCell>Submitted via</TableCell><TableCell align="right">Updated</TableCell></TableRow></TableHead>
            <TableBody>
              {visible.map((r, i) => (
                <TableRow key={r.id} hover sx={{ cursor: "pointer", animation: `rise .3s ease ${Math.min(i, 12) * 20}ms both` }} onClick={() => setSel(r)}>
                  <TableCell><ScoreRing score={r.score} size={34} why={r.why} breakdown={r.breakdown} /></TableCell>
                  <TableCell sx={{ maxWidth: 420 }}>
                    <Typography variant="body2" sx={{ fontWeight: 600 }} noWrap title={r.posting.title}>{r.posting.title || "(untitled)"}</Typography>
                    <Typography variant="caption" noWrap display="block">{r.posting.company || "Unknown company"}{r.posting.location && ` · ${r.posting.location}`}</Typography>
                  </TableCell>
                  <TableCell><StatusChip status={r.status} /></TableCell>
                  <TableCell><Typography variant="body2">{sourceLabel(r.posting.source)}</Typography></TableCell>
                  <TableCell>
                    <Stack direction="row" spacing={0.5}>
                      {r.submission?.channel && <Chip size="small" variant="outlined" label={SUBMITTED[r.submission.channel] || sourceLabel(r.submission.channel)} color={r.submission.verdict === "confirmed" ? "success" : r.submission.verdict === "unconfirmed" ? "warning" : "default"} />}
                      {r.submission?.email && <Chip size="small" variant="outlined" label={`✉ ${r.submission.email.status.replace("_", " ")}`} color={r.submission.email.status === "sent" ? "success" : "default"} />}
                    </Stack>
                  </TableCell>
                  <TableCell align="right"><TimeAgo iso={r.updated_at} /></TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </Box>
      ) : (
        <Box sx={{ display: "grid", gridAutoFlow: "column", gridAutoColumns: "minmax(260px, 1fr)", gap: 2, overflowX: "auto", pb: 1, mx: -1, px: 1 }}>
          {COLUMNS.map((col) => {
            const items = visible.filter((r) => col.statuses.includes(r.status));
            const m = STATUS_META[col.statuses[0]];
            const canDrop = dragId !== null && !items.some((r) => r.id === dragId);
            const isOver = over === col.key && canDrop;
            return (
              <Box key={col.key} onDragOver={(e) => { if (canDrop) { e.preventDefault(); e.dataTransfer.dropEffect = "move"; if (over !== col.key) setOver(col.key); } }} onDragLeave={() => over === col.key && setOver(null)}
                onDrop={(e) => { e.preventDefault(); const id = Number(e.dataTransfer.getData("text/plain")) || dragId; setOver(null); setDragId(null); if (id) moveTo(id, col); }}
                sx={{ bgcolor: isOver ? mix(tokens.signal, 10) : tokens.surfaceAlt, border: `1px ${isOver ? "dashed" : "solid"} ${isOver ? tokens.signal : tokens.line}`, borderRadius: 3, p: 1.25, minHeight: 240, transition: "background .15s, border-color .15s" }}>
                <Tooltip title={col.hint}><Stack direction="row" spacing={1} alignItems="center" sx={{ px: 0.5, mb: 1.25 }}>
                  <Box sx={{ width: 8, height: 8, borderRadius: "50%", bgcolor: m?.color || tokens.ink3 }} />
                  <Typography variant="subtitle2" sx={{ flex: 1 }}>{col.label}</Typography>
                  <Typography variant="caption" sx={{ fontFamily: fonts.mono }}>{items.length}</Typography>
                </Stack></Tooltip>
                <Stack spacing={1}>
                  {items.slice(0, 40).map((r) => <Card key={r.id} r={r} />)}
                  {items.length > 40 && <Typography variant="caption" sx={{ textAlign: "center" }}>+{items.length - 40} more, use the table to see all</Typography>}
                  {!items.length && <Typography variant="caption" sx={{ textAlign: "center", py: 3 }}>{isOver ? `drop to mark ${statusMeta(col.dropTo((rows || []).find((x) => x.id === dragId)?.status || "")).label.toLowerCase()}` : "empty"}</Typography>}
                </Stack>
              </Box>
            );
          })}
        </Box>
      )}
      <JobPanel app={sel} onClose={() => setSel(null)} onChanged={onChanged} />
    </Stack>
  );
}
