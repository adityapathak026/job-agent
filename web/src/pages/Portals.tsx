import { useEffect, useRef, useState } from "react";
import { Alert, Button, Card, CardContent, Chip, IconButton, Stack, TextField, Typography } from "@mui/material";
import DeleteOutlineIcon from "@mui/icons-material/DeleteOutline";
import { useSearchParams } from "react-router-dom";
import { api, del, post, token } from "../api";

export default function Portals() {
  const [params] = useSearchParams();
  const [portals, setPortals] = useState<any[]>([]);
  const [err, setErr] = useState("");
  const [msg, setMsg] = useState("");
  const [live, setLive] = useState(false);
  const [url, setUrl] = useState("");
  const [typed, setTyped] = useState("");
  const [np, setNp] = useState({ label: "", search_url: "", login_url: "" });
  const img = useRef<HTMLImageElement>(null);
  const ws = useRef<WebSocket | null>(null);
  const load = () => api("/api/portals").then(setPortals).catch((e) => setErr(e.message));
  useEffect(() => { load(); return () => ws.current?.close(); }, []);
  useEffect(() => {
    const p = params.get("open"), u = params.get("url");
    if (p) connect(p); else if (u) openUrl(u);
  }, []);
  const attach = () => {
    ws.current?.close();
    const proto = location.protocol === "https:" ? "wss" : "ws";
    const sock = new WebSocket(`${proto}://${location.host}/api/remote/ws?token=${token()}`);
    sock.onmessage = (ev) => {
      const m = JSON.parse(ev.data);
      if (m.type === "frame" && img.current) { img.current.src = `data:image/jpeg;base64,${m.jpeg}`; setUrl(m.url); }
      if (m.type === "error") setErr(m.message);
    };
    sock.onclose = () => setLive(false);
    ws.current = sock;
    setLive(true);
  };
  const connect = async (portal: string) => {
    setErr("");
    try { await post(`/api/portals/${portal}/connect`); attach(); } catch (e: any) { setErr(e.message); }
  };
  const openUrl = async (u: string) => {
    setErr("");
    try { await post("/api/remote/open", { url: u }); attach(); } catch (e: any) { setErr(e.message); }
  };
  const send = (o: any) => ws.current?.readyState === 1 && ws.current.send(JSON.stringify(o));
  const onClick = (e: React.MouseEvent<HTMLImageElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    const sx = 1280 / r.width, sy = 860 / r.height;
    send({ type: "click", x: (e.clientX - r.left) * sx, y: (e.clientY - r.top) * sy });
  };
  const check = async (portal: string) => {
    setErr("");
    try { const r = await post(`/api/portals/${portal}/check`); if (!r.logged_in) setErr(`${portal}: still not logged in`); load(); } catch (e: any) { setErr(e.message); }
  };
  const close = async () => { ws.current?.close(); await post("/api/remote/close"); setLive(false); };
  const addPortal = async () => {
    setErr(""); setMsg("");
    try {
      const r = await post("/api/portals/custom", np);
      setMsg(`Added ${r.label}. It is now searched on every run; use Log in if the board needs an account.`);
      setNp({ label: "", search_url: "", login_url: "" }); load();
    } catch (e: any) { setErr(e.message); }
  };
  const removePortal = async (p: any) => {
    if (!confirm(`Remove ${p.label}? Its saved session is deleted; past applications stay in the pipeline.`)) return;
    try { await del(`/api/portals/custom/${p.id}`); load(); } catch (e: any) { setErr(e.message); }
  };

  return (
    <Stack spacing={2}>
      <Typography variant="h5" fontWeight={700}>Portals</Typography>
      <Typography color="text.secondary">Log in once per portal inside the agent's own browser. Your password goes to the portal, never to this server. Sessions persist until the portal expires them.</Typography>
      {err && <Alert severity="error" onClose={() => setErr("")}>{err}</Alert>}
      {msg && <Alert severity="success" onClose={() => setMsg("")}>{msg}</Alert>}
      <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap>
        {portals.map((p) => (
          <Card key={p.portal} variant="outlined" sx={{ minWidth: 240 }}><CardContent>
            <Stack spacing={1}>
              <Stack direction="row" justifyContent="space-between" alignItems="center" spacing={1}>
                <Typography fontWeight={600} textTransform={p.custom ? "none" : "capitalize"} noWrap title={p.search_url}>{p.label || p.portal}</Typography>
                <Stack direction="row" spacing={0.5} alignItems="center">
                  {p.custom && <Chip size="small" variant="outlined" label="custom" />}
                  <Chip size="small" label={p.status} color={p.status === "connected" ? "success" : p.status === "expired" ? "warning" : "default"} />
                </Stack>
              </Stack>
              <Stack direction="row" spacing={1} alignItems="center">
                {p.needs_login ? <Button size="small" variant="contained" onClick={() => connect(p.portal)}>Log in</Button>
                  : <Chip size="small" label="public board — no login" />}
                <Button size="small" onClick={() => check(p.portal)}>Check</Button>
                {p.custom && <IconButton size="small" aria-label="remove portal" onClick={() => removePortal(p)}><DeleteOutlineIcon fontSize="small" /></IconButton>}
              </Stack>
            </Stack>
          </CardContent></Card>
        ))}
      </Stack>

      <Card variant="outlined"><CardContent>
        <Typography variant="h6" gutterBottom>Add a portal</Typography>
        <Typography variant="body2" color="text.secondary" gutterBottom>
          Any job board works. Search for a role on it, copy the results page address, and replace your search term with <b>{"{query}"}</b>
          (and the location, if the address has one, with <b>{"{location}"}</b>). The agent reads the postings it finds there and applies through the board's own form.
          Example: <code>https://www.foundit.in/srp/results?query={"{query}"}&locations={"{location}"}</code>
        </Typography>
        <Stack direction={{ xs: "column", md: "row" }} spacing={1} alignItems={{ md: "center" }}>
          <TextField size="small" label="Name" value={np.label} onChange={(e) => setNp({ ...np, label: e.target.value })} sx={{ minWidth: 180 }} />
          <TextField size="small" label="Search URL with {query}" value={np.search_url} onChange={(e) => setNp({ ...np, search_url: e.target.value })} sx={{ flex: 1 }} />
          <TextField size="small" label="Login URL (optional)" value={np.login_url} onChange={(e) => setNp({ ...np, login_url: e.target.value })} sx={{ minWidth: 240 }} />
          <Button variant="contained" disabled={!np.label || !np.search_url.includes("{query}")} onClick={addPortal}>Add</Button>
        </Stack>
      </CardContent></Card>

      <Card variant="outlined"><CardContent>
        <Stack direction="row" spacing={1} alignItems="center" sx={{ mb: 1 }}>
          <Typography variant="h6" sx={{ flex: 1 }}>Remote browser {live && <Chip size="small" color="success" label="live" />}</Typography>
          <TextField size="small" value={url} onChange={(e) => setUrl(e.target.value)} sx={{ width: 420 }} onKeyDown={(e) => e.key === "Enter" && send({ type: "navigate", url })} />
          <Button size="small" onClick={() => send({ type: "back" })}>Back</Button>
          <Button size="small" color="warning" onClick={close} disabled={!live}>Close</Button>
        </Stack>
        <Stack direction="row" spacing={1} sx={{ mb: 1 }}>
          <TextField size="small" placeholder="type text here, then Send (or type directly on the frame)" value={typed} onChange={(e) => setTyped(e.target.value)} sx={{ flex: 1 }}
            onKeyDown={(e) => { if (e.key === "Enter") { send({ type: "type", text: typed }); setTyped(""); } }} />
          <Button size="small" onClick={() => { send({ type: "type", text: typed }); setTyped(""); }}>Send</Button>
          <Button size="small" onClick={() => send({ type: "key", key: "Enter" })}>⏎</Button>
          <Button size="small" onClick={() => send({ type: "key", key: "Tab" })}>Tab</Button>
        </Stack>
        <img ref={img} alt="remote browser" onClick={onClick} tabIndex={0}
          onKeyDown={(e) => { e.preventDefault(); if (e.key.length === 1) send({ type: "type", text: e.key }); else send({ type: "key", key: e.key }); }}
          onWheel={(e) => send({ type: "scroll", dy: e.deltaY })}
          style={{ width: "100%", maxWidth: 1280, aspectRatio: "1280/860", background: "#222", borderRadius: 8, cursor: "crosshair", outline: "none" }} />
        <Typography variant="caption" color="text.secondary">Click the frame to focus it, then type. When you have logged in, press <b>Check</b> on that portal.</Typography>
      </CardContent></Card>
    </Stack>
  );
}
