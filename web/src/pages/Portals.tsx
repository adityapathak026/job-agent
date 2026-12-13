import { useEffect, useRef, useState } from "react";
import { Box, Button, Chip, Collapse, Grid, IconButton, Stack, TextField, Tooltip, Typography } from "@mui/material";
import DeleteOutlineRoundedIcon from "@mui/icons-material/DeleteOutlineRounded";
import AddRoundedIcon from "@mui/icons-material/AddRounded";
import ArrowBackRoundedIcon from "@mui/icons-material/ArrowBackRounded";
import KeyboardReturnRoundedIcon from "@mui/icons-material/KeyboardReturnRounded";
import KeyboardTabRoundedIcon from "@mui/icons-material/KeyboardTabRounded";
import { useSearchParams } from "react-router-dom";
import { api, del, post, token } from "../api";
import { fonts, tokens } from "../theme";
import { useApp } from "../components/AppContext";
import { useToast } from "../components/Toast";
import { Dot, PageHeader, Panel, SkeletonRows, TimeAgo, sourceLabel } from "../components/ui";

const STATUS: Record<string, { label: string; color: string }> = {
  connected: { label: "Connected", color: tokens.signal }, expired: { label: "Session expired", color: tokens.amber }, never: { label: "Not connected", color: tokens.ink3 },
  paused: { label: "Paused by stop-loss", color: tokens.rose },
};

export default function Portals() {
  const [params] = useSearchParams();
  const toast = useToast();
  const { refresh } = useApp();
  const [portals, setPortals] = useState<any[] | null>(null);
  const [live, setLive] = useState(false);
  const [activePortal, setActivePortal] = useState("");
  const [url, setUrl] = useState("");
  const [typed, setTyped] = useState("");
  const [busy, setBusy] = useState("");
  const [showAdd, setShowAdd] = useState(false);
  const [np, setNp] = useState({ label: "", search_url: "", login_url: "" });
  const img = useRef<HTMLImageElement>(null);
  const ws = useRef<WebSocket | null>(null);
  const browserRef = useRef<HTMLDivElement>(null);
  const load = () => api("/api/portals").then(setPortals).catch((e) => toast(e.message, "error"));
  useEffect(() => { load(); return () => ws.current?.close(); }, []);
  useEffect(() => { const p = params.get("open"), u = params.get("url"); if (p) connect(p); else if (u) openUrl(u); }, []);

  const attach = () => {
    ws.current?.close();
    const proto = location.protocol === "https:" ? "wss" : "ws";
    const sock = new WebSocket(`${proto}://${location.host}/api/remote/ws?token=${token()}`);
    sock.onmessage = (ev) => { const m = JSON.parse(ev.data); if (m.type === "frame" && img.current) { img.current.src = `data:image/jpeg;base64,${m.jpeg}`; setUrl(m.url); } if (m.type === "error") toast(m.message, "error"); };
    sock.onclose = () => setLive(false);
    ws.current = sock; setLive(true);
    setTimeout(() => browserRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }), 50);
  };
  const connect = async (portal: string) => { setBusy(portal); try { await post(`/api/portals/${portal}/connect`); setActivePortal(portal); attach(); } catch (e: any) { toast(e.message, "error"); } finally { setBusy(""); } };
  const openUrl = async (u: string) => { try { await post("/api/remote/open", { url: u }); attach(); } catch (e: any) { toast(e.message, "error"); } };
  const send = (o: any) => ws.current?.readyState === 1 && ws.current.send(JSON.stringify(o));
  const onClick = (e: React.MouseEvent<HTMLImageElement>) => { const r = e.currentTarget.getBoundingClientRect(); send({ type: "click", x: (e.clientX - r.left) * (1280 / r.width), y: (e.clientY - r.top) * (860 / r.height) }); };
  const check = async (portal: string) => {
    setBusy(portal);
    try { const r = await post(`/api/portals/${portal}/check`); toast(r.logged_in ? `${sourceLabel(portal)} connected` : `${sourceLabel(portal)}: still not logged in${r.error ? ` (${r.error})` : ""}`, r.logged_in ? "success" : "warning"); load(); refresh(); }
    catch (e: any) { toast(e.message, "error"); } finally { setBusy(""); }
  };
  const close = async () => { ws.current?.close(); await post("/api/remote/close"); setLive(false); setActivePortal(""); };
  const addPortal = async () => {
    setBusy("add");
    try { const r = await post("/api/portals/custom", np); toast(`Added ${r.label}. It is searched on every run.`); setNp({ label: "", search_url: "", login_url: "" }); setShowAdd(false); load(); }
    catch (e: any) { toast(e.message, "error"); } finally { setBusy(""); }
  };
  const removePortal = async (p: any) => {
    if (!confirm(`Remove ${p.label}? Its saved session is deleted; past applications stay in the pipeline.`)) return;
    try { await del(`/api/portals/custom/${p.id}`); toast(`Removed ${p.label}`); load(); } catch (e: any) { toast(e.message, "error"); }
  };

  return (
    <Stack spacing={2.5}>
      <PageHeader title="Portals" subtitle="Log in once per portal inside the agent's own browser. Your password goes to the portal, never to this server. Sessions persist until the portal expires them."
        actions={<Button variant={showAdd ? "outlined" : "contained"} startIcon={<AddRoundedIcon />} onClick={() => setShowAdd((v) => !v)}>Add a portal</Button>} />

      <Collapse in={showAdd} unmountOnExit>
        <Panel title="Add any job board" caption={<>Search for a role on the board, copy the results page address, and replace your search term with <b>{"{query}"}</b> (and the location, if present, with <b>{"{location}"}</b>). The agent reads postings from that page and applies through the board's own form.</>}>
          <Typography variant="caption" sx={{ display: "block", mb: 1.5, fontFamily: fonts.mono }}>e.g. https://www.foundit.in/srp/results?query={"{query}"}&locations={"{location}"}</Typography>
          <Grid container spacing={1.5} alignItems="center">
            <Grid item xs={12} md={2.5}><TextField fullWidth label="Name" value={np.label} onChange={(e) => setNp({ ...np, label: e.target.value })} /></Grid>
            <Grid item xs={12} md={5}><TextField fullWidth label="Search URL with {query}" value={np.search_url} onChange={(e) => setNp({ ...np, search_url: e.target.value })} error={!!np.search_url && !np.search_url.includes("{query}")} helperText={!!np.search_url && !np.search_url.includes("{query}") ? "must contain {query}" : " "} /></Grid>
            <Grid item xs={12} md={3}><TextField fullWidth label="Login URL (optional)" value={np.login_url} onChange={(e) => setNp({ ...np, login_url: e.target.value })} /></Grid>
            <Grid item xs={12} md={1.5}><Button fullWidth variant="contained" disabled={busy === "add" || !np.label || !np.search_url.includes("{query}")} onClick={addPortal}>Add</Button></Grid>
          </Grid>
        </Panel>
      </Collapse>

      {portals === null ? <SkeletonRows rows={2} height={120} /> : (
        <Grid container spacing={2}>
          {portals.map((p, i) => {
            const st = STATUS[p.status] || STATUS.never;
            const active = activePortal === p.portal && live;
            return (
              <Grid item xs={12} sm={6} md={4} key={p.portal}>
                <Box sx={{ p: 2, height: "100%", bgcolor: tokens.surface, border: `1px solid ${active ? tokens.signal : tokens.line}`, borderRadius: 3, transition: "all .15s", animation: `rise .3s ease ${i * 40}ms both`, "&:hover": { borderColor: active ? tokens.signal : tokens.lineStrong, boxShadow: "0 6px 18px rgba(21,23,28,.05)" } }}>
                  <Stack direction="row" spacing={1} alignItems="center">
                    <Box sx={{ width: 34, height: 34, borderRadius: 2, bgcolor: tokens.surfaceAlt, border: `1px solid ${tokens.line}`, display: "grid", placeItems: "center", fontFamily: fonts.display, fontWeight: 700, fontSize: 14 }}>{(p.label || p.portal).slice(0, 1).toUpperCase()}</Box>
                    <Box sx={{ flex: 1, minWidth: 0 }}>
                      <Typography variant="subtitle1" noWrap title={p.search_url}>{p.custom ? p.label : sourceLabel(p.portal)}</Typography>
                      <Stack direction="row" spacing={0.75} alignItems="center"><Dot color={st.color} /><Typography variant="caption">{p.needs_login ? st.label : "Public board, no login"}{p.last_checked && <> · checked <TimeAgo iso={p.last_checked} /></>}</Typography></Stack>
                    </Box>
                    {p.custom && <Chip size="small" variant="outlined" label="custom" />}
                  </Stack>
                  {p.status === "paused" && <Typography variant="caption" sx={{ display: "block", mt: 1, color: tokens.rose }}>{p.note}. Check the account in your own browser first.</Typography>}
                  <Stack direction="row" spacing={1} alignItems="center" sx={{ mt: 2 }}>
                    {p.status === "paused" && <Button size="small" variant="contained" color="error" disabled={busy === p.portal} onClick={async () => { setBusy(p.portal); try { await post(`/api/portals/${p.portal}/resume`); toast(`${sourceLabel(p.portal)} resumed`); load(); refresh(); } catch (e: any) { toast(e.message, "error"); } finally { setBusy(""); } }}>Resume</Button>}
                    {p.needs_login && p.status !== "paused" && <Button size="small" variant={p.status === "connected" ? "outlined" : "contained"} disabled={busy === p.portal} onClick={() => connect(p.portal)}>{p.status === "connected" ? "Re-login" : "Log in"}</Button>}
                    <Button size="small" disabled={busy === p.portal} onClick={() => check(p.portal)}>{busy === p.portal ? "Checking…" : "Check"}</Button>
                    <Box sx={{ flex: 1 }} />
                    {p.custom && <Tooltip title="Remove this portal"><IconButton size="small" onClick={() => removePortal(p)}><DeleteOutlineRoundedIcon fontSize="small" /></IconButton></Tooltip>}
                  </Stack>
                </Box>
              </Grid>
            );
          })}
        </Grid>
      )}

      <Box ref={browserRef}>
        <Panel title={<Stack direction="row" spacing={1} alignItems="center"><span>Remote browser</span>{live && <Chip size="small" label="live" sx={{ bgcolor: tokens.signalSoft, color: tokens.signal }} />}</Stack>}
          caption={live ? "Click the frame to focus it and type as you would on the real site. When you are signed in, press Check on that portal." : "Opens when you press Log in on a portal. Nothing you type here is stored by the agent."}
          actions={<Button size="small" color="warning" onClick={close} disabled={!live}>Close session</Button>}>
          <Stack direction="row" spacing={1} sx={{ mb: 1 }}>
            <Tooltip title="Back"><span><IconButton size="small" disabled={!live} onClick={() => send({ type: "back" })}><ArrowBackRoundedIcon fontSize="small" /></IconButton></span></Tooltip>
            <TextField fullWidth value={url} onChange={(e) => setUrl(e.target.value)} placeholder="address" disabled={!live} inputProps={{ style: { fontFamily: fonts.mono, fontSize: 12 } }} onKeyDown={(e) => e.key === "Enter" && send({ type: "navigate", url })} />
          </Stack>
          <Stack direction="row" spacing={1} sx={{ mb: 1 }}>
            <TextField fullWidth placeholder="type text here and press Enter, or type directly on the frame" value={typed} disabled={!live} onChange={(e) => setTyped(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") { send({ type: "type", text: typed }); setTyped(""); } }} />
            <Tooltip title="Send Enter"><span><IconButton size="small" disabled={!live} onClick={() => send({ type: "key", key: "Enter" })}><KeyboardReturnRoundedIcon fontSize="small" /></IconButton></span></Tooltip>
            <Tooltip title="Send Tab"><span><IconButton size="small" disabled={!live} onClick={() => send({ type: "key", key: "Tab" })}><KeyboardTabRoundedIcon fontSize="small" /></IconButton></span></Tooltip>
          </Stack>
          <Box sx={{ position: "relative", borderRadius: 2, overflow: "hidden", border: `1px solid ${tokens.line}`, bgcolor: "#1b1d22", aspectRatio: "1280/860", maxWidth: 1280 }}>
            <img ref={img} alt="remote browser" onClick={onClick} tabIndex={0}
              onKeyDown={(e) => { e.preventDefault(); if (e.key.length === 1) send({ type: "type", text: e.key }); else send({ type: "key", key: e.key }); }}
              onWheel={(e) => send({ type: "scroll", dy: e.deltaY })}
              style={{ width: "100%", height: "100%", display: "block", cursor: live ? "crosshair" : "default", outline: "none", opacity: live ? 1 : 0 }} />
            {!live && <Box sx={{ position: "absolute", inset: 0, display: "grid", placeItems: "center", color: "#8A8F99", fontSize: 14 }}>No session open</Box>}
          </Box>
        </Panel>
      </Box>
    </Stack>
  );
}
