import { useEffect, useState } from "react";
import { Navigate, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { Avatar, Badge, Box, Drawer, IconButton, List, ListItemButton, ListItemIcon, ListItemText, Stack, Tooltip, Typography, useMediaQuery } from "@mui/material";
import GridViewRoundedIcon from "@mui/icons-material/GridViewRounded";
import ViewKanbanRoundedIcon from "@mui/icons-material/ViewKanbanRounded";
import TaskAltRoundedIcon from "@mui/icons-material/TaskAltRounded";
import HistoryRoundedIcon from "@mui/icons-material/HistoryRounded";
import HubRoundedIcon from "@mui/icons-material/HubRounded";
import PersonRoundedIcon from "@mui/icons-material/PersonRounded";
import TuneRoundedIcon from "@mui/icons-material/TuneRounded";
import MenuRoundedIcon from "@mui/icons-material/MenuRounded";
import LogoutRoundedIcon from "@mui/icons-material/LogoutRounded";
import LightModeRoundedIcon from "@mui/icons-material/LightModeRounded";
import DarkModeRoundedIcon from "@mui/icons-material/DarkModeRounded";
import BrightnessAutoRoundedIcon from "@mui/icons-material/BrightnessAutoRounded";
import { setToken, token } from "./api";
import { fonts, mix, tokens } from "./theme";
import { useThemeMode } from "./components/ThemeMode";
import { AppProvider, useApp } from "./components/AppContext";
import { Dot } from "./components/ui";
import Login from "./pages/Login";
import Dashboard from "./pages/Dashboard";
import Pipeline from "./pages/Pipeline";
import Tasks from "./pages/Tasks";
import Runs from "./pages/Runs";
import ProfilePage from "./pages/Profile";
import Settings from "./pages/Settings";
import Portals from "./pages/Portals";

const NAV = [
  { to: "/", label: "Overview", icon: <GridViewRoundedIcon fontSize="small" /> },
  { to: "/pipeline", label: "Pipeline", icon: <ViewKanbanRoundedIcon fontSize="small" /> },
  { to: "/tasks", label: "Needs you", icon: <TaskAltRoundedIcon fontSize="small" /> },
  { to: "/runs", label: "Runs", icon: <HistoryRoundedIcon fontSize="small" /> },
  { to: "/portals", label: "Portals", icon: <HubRoundedIcon fontSize="small" /> },
  { to: "/profile", label: "Profile", icon: <PersonRoundedIcon fontSize="small" /> },
  { to: "/settings", label: "Settings", icon: <TuneRoundedIcon fontSize="small" /> },
];
const WIDTH = 236;

function Brand() {
  const { summary } = useApp();
  const state = !summary ? "idle" : summary.running ? "working" : summary.user_paused || summary.global_paused ? "paused" : "idle";
  const color = state === "working" ? tokens.signal : state === "paused" ? tokens.amber : tokens.ink3;
  return (
    <Stack direction="row" spacing={1.25} alignItems="center" sx={{ px: 2.5, py: 2.25 }}>
      <Box sx={{ width: 30, height: 30, borderRadius: 2, bgcolor: tokens.inverse, color: tokens.inverseText, display: "grid", placeItems: "center", fontFamily: fonts.display, fontWeight: 700, fontSize: 15, letterSpacing: "-0.04em" }}>ja</Box>
      <Box sx={{ flex: 1 }}>
        <Typography sx={{ fontFamily: fonts.display, fontWeight: 600, fontSize: 15, lineHeight: 1.1, letterSpacing: "-0.01em" }}>Job Agent</Typography>
        <Stack direction="row" spacing={0.75} alignItems="center"><Dot color={color} pulse={state === "working"} /><Typography variant="caption">{state === "working" ? "working" : state === "paused" ? "paused" : "idle"}</Typography></Stack>
      </Box>
    </Stack>
  );
}

function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  const loc = useLocation(); const nav = useNavigate();
  const { tasks, me } = useApp();
  const { mode, cycle } = useThemeMode();
  const ModeIcon = mode === "dark" ? DarkModeRoundedIcon : mode === "light" ? LightModeRoundedIcon : BrightnessAutoRoundedIcon;
  return (
    <Box sx={{ height: "100%", display: "flex", flexDirection: "column", bgcolor: tokens.surfaceAlt }}>
      <Brand />
      <List sx={{ px: 1.5, flex: 1 }}>
        {NAV.map((n) => {
          const active = loc.pathname === n.to;
          return (
            <ListItemButton key={n.to} selected={active} onClick={() => { nav(n.to); onNavigate?.(); }}
              sx={{ mb: 0.25, py: 0.9, color: active ? tokens.ink : tokens.ink2, "&.Mui-selected": { bgcolor: mix(tokens.ink, 6), "&:hover": { bgcolor: mix(tokens.ink, 8) } }, "&:hover": { bgcolor: mix(tokens.ink, 4) } }}>
              <ListItemIcon sx={{ minWidth: 32, color: active ? tokens.ink : tokens.ink3 }}>{n.icon}</ListItemIcon>
              <ListItemText primary={n.label} primaryTypographyProps={{ fontSize: "0.875rem", fontWeight: active ? 600 : 500 }} />
              {n.to === "/tasks" && tasks.length > 0 && <Badge badgeContent={tasks.length} color="warning" sx={{ mr: 1.5, "& .MuiBadge-badge": { fontFamily: fonts.mono, fontWeight: 600 } }} />}
            </ListItemButton>
          );
        })}
      </List>
      <Stack direction="row" spacing={1} alignItems="center" sx={{ px: 2, py: 1.5, borderTop: `1px solid ${tokens.line}` }}>
        <Avatar sx={{ width: 28, height: 28, fontSize: 13, bgcolor: tokens.signalSoft, color: tokens.signal, fontWeight: 700 }}>{(me?.name || me?.email || "?").slice(0, 1).toUpperCase()}</Avatar>
        <Box sx={{ flex: 1, minWidth: 0 }}>
          <Typography variant="body2" noWrap sx={{ fontWeight: 600 }}>{me?.name || "You"}</Typography>
          <Typography variant="caption" noWrap display="block">{me?.email}</Typography>
        </Box>
        <Tooltip title={`Theme: ${mode}. Click to switch`}><IconButton size="small" onClick={cycle} aria-label="switch theme"><ModeIcon fontSize="small" /></IconButton></Tooltip>
        <Tooltip title="Sign out"><IconButton size="small" onClick={() => { setToken(null); location.href = "/login"; }}><LogoutRoundedIcon fontSize="small" /></IconButton></Tooltip>
      </Stack>
    </Box>
  );
}

function Shell() {
  const mobile = useMediaQuery("(max-width:900px)");
  const [open, setOpen] = useState(false);
  const loc = useLocation();
  useEffect(() => { window.scrollTo({ top: 0 }); }, [loc.pathname]);
  return (
    <Box sx={{ display: "flex", minHeight: "100vh" }}>
      {mobile ? (
        <Drawer open={open} onClose={() => setOpen(false)} PaperProps={{ sx: { width: WIDTH } }}><Sidebar onNavigate={() => setOpen(false)} /></Drawer>
      ) : (
        <Box component="nav" sx={{ width: WIDTH, flexShrink: 0, position: "sticky", top: 0, height: "100vh", borderRight: `1px solid ${tokens.line}` }}><Sidebar /></Box>
      )}
      <Box component="main" sx={{ flex: 1, minWidth: 0 }}>
        {mobile && (
          <Stack direction="row" alignItems="center" spacing={1} sx={{ px: 1.5, py: 1, borderBottom: `1px solid ${tokens.line}`, bgcolor: tokens.surface, position: "sticky", top: 0, zIndex: 5 }}>
            <IconButton onClick={() => setOpen(true)} aria-label="open navigation"><MenuRoundedIcon /></IconButton>
            <Typography sx={{ fontFamily: fonts.display, fontWeight: 600 }}>Job Agent</Typography>
          </Stack>
        )}
        <Box sx={{ p: { xs: 2, sm: 3, lg: 4 }, maxWidth: 1320, mx: "auto" }}>
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/pipeline" element={<Pipeline />} />
            <Route path="/tasks" element={<Tasks />} />
            <Route path="/runs" element={<Runs />} />
            <Route path="/portals" element={<Portals />} />
            <Route path="/profile" element={<ProfilePage />} />
            <Route path="/settings" element={<Settings />} />
            <Route path="/login" element={<Navigate to="/" />} />
            <Route path="*" element={<Navigate to="/" />} />
          </Routes>
        </Box>
      </Box>
    </Box>
  );
}

export default function App() {
  if (!token()) return <Routes><Route path="*" element={<Login />} /></Routes>;
  return <AppProvider><Shell /></AppProvider>;
}
