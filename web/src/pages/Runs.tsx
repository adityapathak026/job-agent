import { useEffect, useMemo, useState } from "react";
import { Box, Button, Chip, Collapse, Stack, Tab, Tabs, Tooltip, Typography } from "@mui/material";
import HistoryRoundedIcon from "@mui/icons-material/HistoryRounded";
import { api } from "../api";
import { fonts, tokens } from "../theme";
import { useApp } from "../components/AppContext";
import AgentPulse from "../components/AgentPulse";
import { EmptyState, PageHeader, SkeletonRows, TimeAgo } from "../components/ui";

const RUN_COLOR: Record<string, string> = { done: tokens.signal, running: tokens.sky, failed: tokens.rose, aborted: tokens.amber };

function duration(a?: string, b?: string | null) {
  if (!a) return "";
  const ms = (b ? new Date(b).getTime() : Date.now()) - new Date(a).getTime();
  const m = Math.floor(ms / 60000), s = Math.floor((ms % 60000) / 1000);
  return m ? `${m}m ${s}s` : `${s}s`;
}

export default function Runs() {
  const { summary } = useApp();
  const [runs, setRuns] = useState<any[] | null>(null);
  const [openId, setOpenId] = useState<number | null>(null);
  const [detail, setDetail] = useState<any>(null);
  const [tab, setTab] = useState<"report" | "log">("report");
  useEffect(() => { api("/api/runs").then(setRuns); }, [summary?.running, summary?.last_run?.id]);
  useEffect(() => {
    if (openId === null) { setDetail(null); return; }
    let stop = false;
    const tick = () => api(`/api/runs/${openId}`).then((d) => !stop && setDetail(d));
    tick();
    const id = setInterval(tick, detail?.status === "running" ? 4000 : 60000);
    return () => { stop = true; clearInterval(id); };
  }, [openId, detail?.status]);

  const scanned = (c: any) => Object.values(c?.scanned || {}).reduce((a: number, b: any) => a + Number(b), 0) as number;
  const logLines = useMemo(() => (detail?.log || "").split("\n").filter(Boolean), [detail?.log]);

  return (
    <Stack spacing={2.5}>
      <PageHeader title="Runs" subtitle="Each run is one full cycle: discover, score, apply, track outcomes, handle mail. The log is the agent's own account of what it did." />
      <AgentPulse compact />
      {runs === null ? <SkeletonRows rows={6} /> : !runs.length ? <EmptyState icon={<HistoryRoundedIcon />} title="No runs yet" body="Press Run now above, or wait for the daily schedule." /> : (
        <Stack spacing={1}>
          {runs.map((r, i) => {
            const open = openId === r.id;
            const c = r.counts || {};
            return (
              <Box key={r.id} sx={{ bgcolor: tokens.surface, border: `1px solid ${open ? tokens.lineStrong : tokens.line}`, borderRadius: 2.5, overflow: "hidden", animation: `rise .3s ease ${Math.min(i, 8) * 30}ms both`, transition: "border-color .15s" }}>
                <Stack direction="row" spacing={2} alignItems="center" onClick={() => { setOpenId(open ? null : r.id); setTab("report"); }} sx={{ p: 2, cursor: "pointer", "&:hover": { bgcolor: tokens.surfaceAlt } }}>
                  <Box sx={{ width: 8, height: 8, borderRadius: "50%", bgcolor: RUN_COLOR[r.status] || tokens.ink3, animation: r.status === "running" ? "pulse 1.6s ease-out infinite" : "none", flexShrink: 0 }} />
                  <Box sx={{ minWidth: 150 }}>
                    <Typography variant="subtitle2">Run #{r.id} <Typography component="span" variant="caption" sx={{ textTransform: "capitalize" }}>· {r.trigger}</Typography></Typography>
                    <Typography variant="caption" display="block">{new Date(r.started_at).toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })} · {duration(r.started_at, r.ended_at)}</Typography>
                  </Box>
                  <Stack direction="row" spacing={0.75} flexWrap="wrap" useFlexGap sx={{ flex: 1 }}>
                    <Chip size="small" label={r.status} sx={{ bgcolor: `${RUN_COLOR[r.status] || tokens.ink3}1A`, color: RUN_COLOR[r.status] || tokens.ink3, textTransform: "capitalize" }} />
                    {scanned(c) > 0 && <Tooltip title={Object.entries(c.scanned || {}).map(([k, v]) => `${k}: ${v}`).join(" · ")}><Chip size="small" variant="outlined" label={`${scanned(c)} scanned`} /></Tooltip>}
                    {c.new > 0 && <Chip size="small" variant="outlined" label={`${c.new} new`} />}
                    {c.shortlisted > 0 && <Chip size="small" variant="outlined" label={`${c.shortlisted} shortlisted`} />}
                    {c.applied > 0 && <Chip size="small" label={`${c.applied} applied`} sx={{ bgcolor: tokens.signalSoft, color: tokens.signal }} />}
                    {c.needs_human > 0 && <Chip size="small" label={`${c.needs_human} need you`} sx={{ bgcolor: tokens.amberSoft, color: tokens.amber }} />}
                    {c.emailed > 0 && <Chip size="small" variant="outlined" label={`${c.emailed} e-mailed`} />}
                    {c.dry_run > 0 && <Chip size="small" variant="outlined" label={`${c.dry_run} dry-run`} />}
                  </Stack>
                  <TimeAgo iso={r.ended_at || r.started_at} />
                </Stack>
                <Collapse in={open} unmountOnExit>
                  <Box sx={{ borderTop: `1px solid ${tokens.line}`, bgcolor: tokens.surfaceAlt }}>
                    <Tabs value={tab} onChange={(_, v) => setTab(v)} sx={{ px: 2, borderBottom: `1px solid ${tokens.line}` }}>
                      <Tab value="report" label="Report" /><Tab value="log" label={`Log${logLines.length ? ` · ${logLines.length} lines` : ""}`} />
                    </Tabs>
                    <Box sx={{ p: 2 }}>
                      {!detail ? <SkeletonRows rows={3} height={20} /> : tab === "report" ? (
                        <Stack spacing={0.5}>{(detail.report || "(no report yet)").split("\n").map((l: string, j: number) => <Typography key={j} variant="body2" sx={{ fontFamily: fonts.mono, fontSize: 13 }}>{l}</Typography>)}</Stack>
                      ) : (
                        <Box sx={{ bgcolor: tokens.code, color: tokens.codeText, borderRadius: 2, p: 2, maxHeight: 480, overflow: "auto", fontFamily: fonts.mono, fontSize: 12, lineHeight: 1.6 }}>
                          {logLines.length ? logLines.map((l: string, j: number) => {
                            const warn = /failed|exception|error|timed out|aborted/i.test(l), good = /: applied|confirmation seen|sent \(/i.test(l);
                            return <Box key={j} sx={{ color: warn ? "#FCA5A5" : good ? "#86EFAC" : undefined, whiteSpace: "pre-wrap" }}>{l}</Box>;
                          }) : <Box sx={{ opacity: 0.6 }}>(empty)</Box>}
                        </Box>
                      )}
                      {detail?.status === "running" && <Typography variant="caption" sx={{ display: "block", mt: 1 }}>Refreshing every 4 s while the run is live.</Typography>}
                      {detail && tab === "log" && <Button size="small" sx={{ mt: 1 }} onClick={() => navigator.clipboard.writeText(detail.log || "")}>Copy log</Button>}
                    </Box>
                  </Box>
                </Collapse>
              </Box>
            );
          })}
        </Stack>
      )}
    </Stack>
  );
}
