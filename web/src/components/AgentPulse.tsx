import { useEffect, useMemo, useRef, useState } from "react";
import { Box, Button, Chip, Collapse, IconButton, Stack, Tooltip, Typography } from "@mui/material";
import { alpha } from "@mui/material/styles";
import PlayArrowRoundedIcon from "@mui/icons-material/PlayArrowRounded";
import PauseRoundedIcon from "@mui/icons-material/PauseRounded";
import ExpandMoreRoundedIcon from "@mui/icons-material/ExpandMoreRounded";
import { Link } from "react-router-dom";
import { api, post } from "../api";
import { fonts, tokens } from "../theme";
import { Dot, timeAgo } from "./ui";
import { useToast } from "./Toast";
import { useApp } from "./AppContext";

/** The agent's live state, derived from the real run log (no simulation):
 *  which stage it is in, what it just did, and what comes next. */
const STAGES = ["Discover", "Score", "Apply", "Track", "Mail"] as const;
const MARKERS: [RegExp, number][] = [
  [/follow-up|sent-mail sync|email ->|mail alerts/i, 4],
  [/inbox:|applied-status|portal status/i, 3],
  [/shortlisted in queue|#\d+ .*: (applied|skipped|needs_human|incomplete|dry_run|failed|expired)|off-site ->|cap reached/i, 2],
  [/new postings to score|could not be scored/i, 1],
  [/: \d+ postings|not logged in|login check|ats boards|mode=/i, 0],
];
function stageOf(log: string): number {
  const lines = log.trim().split("\n").reverse();
  for (const l of lines) for (const [re, idx] of MARKERS) if (re.test(l)) return idx;
  return 0;
}
function humanize(line: string): string {
  return line.replace(/^\d{2}:\d{2}:\d{2}\s+/, "").replace(/^#(\d+)\s+/, "").slice(0, 160);
}

export default function AgentPulse({ compact = false }: { compact?: boolean }) {
  const { summary: s, refresh } = useApp();
  const toast = useToast();
  const [run, setRun] = useState<any>(null);
  const [open, setOpen] = useState(!compact);
  const [busy, setBusy] = useState(false);
  const feedRef = useRef<HTMLDivElement>(null);

  // While a run is live, tail its log every 3s.
  useEffect(() => {
    if (!s?.running) { setRun(null); return; }
    let stop = false;
    const tick = async () => {
      try {
        const runs = await api("/api/runs");
        const live = runs.find((r: any) => r.status === "running") || runs[0];
        if (live && !stop) setRun(await api(`/api/runs/${live.id}`));
      } catch {}
    };
    tick();
    const id = setInterval(tick, 3000);
    return () => { stop = true; clearInterval(id); };
  }, [s?.running]);
  useEffect(() => { feedRef.current?.scrollTo({ top: feedRef.current.scrollHeight, behavior: "smooth" }); }, [run?.log]);

  const stage = useMemo(() => (run?.log ? stageOf(run.log) : 0), [run?.log]);
  const tail: string[] = useMemo(() => String(run?.log || "").trim().split("\n").filter(Boolean).slice(-8), [run?.log]);
  if (!s) return null;

  const paused = s.user_paused || s.global_paused;
  const state = s.running ? "working" : paused ? "paused" : "idle";
  const color = state === "working" ? tokens.signal : state === "paused" ? tokens.amber : tokens.ink3;
  const headline = state === "working" ? `Working now · ${STAGES[stage].toLowerCase()}ing` : state === "paused" ? (s.global_paused ? "Paused by operator" : "Paused by you") : "Idle";
  const sub = state === "working" ? (tail.length ? humanize(tail[tail.length - 1]) : "starting the browser…")
    : state === "paused" ? "No runs will start until resumed."
    : s.next_run ? `Next run ${new Date(s.next_run).toLocaleString(undefined, { weekday: "short", hour: "2-digit", minute: "2-digit" })}` + (s.last_run ? ` · last run ${timeAgo(s.last_run.ended_at || s.last_run.started_at)}` : "") : "";

  const act = async (fn: () => Promise<any>, ok: string) => { setBusy(true); try { await fn(); toast(ok); await refresh(); } catch (e: any) { toast(e.message, "error"); } finally { setBusy(false); } };
  const canRun = !s.running && !paused;

  return (
    <Box sx={{ border: `1px solid ${state === "working" ? alpha(tokens.signal, 0.35) : tokens.line}`, borderRadius: 3, bgcolor: state === "working" ? alpha(tokens.signalSoft, 0.55) : tokens.surface, p: 2, transition: "all .3s ease" }}>
      <Stack direction="row" spacing={1.5} alignItems="center">
        <Dot color={color} pulse={state === "working"} />
        <Box sx={{ flex: 1, minWidth: 0 }}>
          <Typography variant="subtitle1" sx={{ lineHeight: 1.2 }}>{headline}</Typography>
          <Typography variant="body2" color="text.secondary" noWrap>{sub}</Typography>
        </Box>
        {state === "working" && run && <Chip size="small" label={`run #${run.id}`} variant="outlined" />}
        {!s.running && (
          <Tooltip title={s.user_paused ? "Resume the agent" : "Pause the agent"}>
            <span><IconButton size="small" disabled={busy || s.global_paused} onClick={() => act(() => post("/api/profile/pause", { paused: !s.user_paused, reason: "dashboard" }), s.user_paused ? "Agent resumed" : "Agent paused")}>
              {s.user_paused ? <PlayArrowRoundedIcon /> : <PauseRoundedIcon />}
            </IconButton></span>
          </Tooltip>
        )}
        <Button variant="contained" size="small" disabled={!canRun || busy} startIcon={<PlayArrowRoundedIcon />}
          onClick={() => act(() => post("/api/runs"), "Run started. Watch the agent work below.")}>{s.running ? "Running…" : "Run now"}</Button>
        {state === "working" && <IconButton size="small" onClick={() => setOpen((o) => !o)} sx={{ transform: open ? "rotate(180deg)" : "none", transition: "transform .2s" }}><ExpandMoreRoundedIcon /></IconButton>}
      </Stack>

      {state === "working" && (
        <Collapse in={open}>
          <Stack direction="row" spacing={0} sx={{ mt: 2, mb: 1.5 }}>
            {STAGES.map((st, i) => (
              <Stack key={st} direction="row" alignItems="center" sx={{ flex: i < STAGES.length - 1 ? 1 : "none" }}>
                <Tooltip title={i < stage ? "done" : i === stage ? "in progress" : "up next"}>
                  <Box sx={{ display: "flex", alignItems: "center", gap: 0.75 }}>
                    <Box sx={{ width: 18, height: 18, borderRadius: "50%", display: "grid", placeItems: "center", fontSize: 10, fontFamily: fonts.mono, fontWeight: 600,
                      bgcolor: i < stage ? tokens.signal : i === stage ? tokens.surface : tokens.surfaceAlt, color: i < stage ? "#fff" : i === stage ? tokens.signal : tokens.ink3,
                      border: `2px solid ${i <= stage ? tokens.signal : tokens.line}`, animation: i === stage ? "pulse 1.6s ease-out infinite" : "none" }}>{i < stage ? "✓" : i + 1}</Box>
                    <Typography variant="caption" sx={{ color: i <= stage ? tokens.ink : tokens.ink3, fontWeight: i === stage ? 600 : 400 }}>{st}</Typography>
                  </Box>
                </Tooltip>
                {i < STAGES.length - 1 && <Box sx={{ flex: 1, height: 2, mx: 1, bgcolor: i < stage ? tokens.signal : tokens.line, transition: "background .4s" }} />}
              </Stack>
            ))}
          </Stack>
          <Box ref={feedRef} sx={{ bgcolor: tokens.ink, color: "#D7DAE0", borderRadius: 2, p: 1.5, maxHeight: 168, overflow: "auto", fontFamily: fonts.mono, fontSize: 12, lineHeight: 1.6 }}>
            {tail.length ? tail.map((l, i) => <Box key={i} sx={{ opacity: 0.55 + (i / tail.length) * 0.45, animation: "rise .3s ease both" }}>{humanize(l)}</Box>) : <Box sx={{ opacity: 0.6 }}>Opening the browser…</Box>}
          </Box>
          <Typography variant="caption" sx={{ display: "block", mt: 1 }}>Live from the run log. <Link to="/runs" style={{ color: "inherit" }}>Full log on Runs →</Link></Typography>
        </Collapse>
      )}

      {state !== "working" && s.last_run?.counts && !compact && (
        <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap sx={{ mt: 1.5 }}>
          {[["new", "discovered"], ["shortlisted", "shortlisted"], ["applied", "applied"], ["needs_human", "need you"], ["emailed", "e-mailed"], ["skipped", "skipped"]].map(([k, l]) =>
            s.last_run.counts[k] ? <Chip key={k} size="small" variant="outlined" label={`${s.last_run.counts[k]} ${l}`} /> : null)}
          <Typography variant="caption" sx={{ alignSelf: "center" }}>in the last run · <Link to="/runs" style={{ color: "inherit" }}>details</Link></Typography>
        </Stack>
      )}
    </Box>
  );
}
