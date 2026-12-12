import { useEffect, useState } from "react";
import { Navigate, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { AppBar, Box, Button, Chip, Drawer, List, ListItemButton, ListItemIcon, ListItemText, Toolbar, Typography } from "@mui/material";
import DashboardIcon from "@mui/icons-material/Dashboard";
import ViewKanbanIcon from "@mui/icons-material/ViewKanban";
import TaskAltIcon from "@mui/icons-material/TaskAlt";
import HistoryIcon from "@mui/icons-material/History";
import PersonIcon from "@mui/icons-material/Person";
import SettingsIcon from "@mui/icons-material/Settings";
import LinkIcon from "@mui/icons-material/Link";
import { api, setToken, token } from "./api";
import Login from "./pages/Login";
import Dashboard from "./pages/Dashboard";
import Pipeline from "./pages/Pipeline";
import Tasks from "./pages/Tasks";
import Runs from "./pages/Runs";
import ProfilePage from "./pages/Profile";
import Settings from "./pages/Settings";
import Portals from "./pages/Portals";

const NAV = [
  { to: "/", label: "Dashboard", icon: <DashboardIcon /> },
  { to: "/pipeline", label: "Pipeline", icon: <ViewKanbanIcon /> },
  { to: "/tasks", label: "Needs you", icon: <TaskAltIcon /> },
  { to: "/runs", label: "Runs", icon: <HistoryIcon /> },
  { to: "/portals", label: "Portals", icon: <LinkIcon /> },
  { to: "/profile", label: "Profile", icon: <PersonIcon /> },
  { to: "/settings", label: "Settings", icon: <SettingsIcon /> },
];

export default function App() {
  const loc = useLocation();
  const nav = useNavigate();
  const [me, setMe] = useState<any>(null);
  const [tasks, setTasks] = useState(0);

  useEffect(() => {
    if (!token()) return;
    api("/api/auth/me").then(setMe).catch(() => setToken(null));
    const tick = () => api("/api/tasks").then((t) => setTasks(t.length)).catch(() => {});
    tick();
    const id = setInterval(tick, 20000);
    return () => clearInterval(id);
  }, [loc.pathname]);

  if (!token()) return <Routes><Route path="*" element={<Login />} /></Routes>;

  return (
    <Box sx={{ display: "flex", minHeight: "100vh" }}>
      <Drawer variant="permanent" sx={{ width: 220, "& .MuiDrawer-paper": { width: 220, boxSizing: "border-box", borderRight: "1px solid #e5e7eb" } }}>
        <Toolbar><Typography variant="h6" fontWeight={700}>Job Agent</Typography></Toolbar>
        <List>
          {NAV.map((n) => (
            <ListItemButton key={n.to} selected={loc.pathname === n.to} onClick={() => nav(n.to)}>
              <ListItemIcon>{n.icon}</ListItemIcon>
              <ListItemText primary={n.label} />
              {n.to === "/tasks" && tasks > 0 && <Chip size="small" color="warning" label={tasks} />}
            </ListItemButton>
          ))}
        </List>
      </Drawer>
      <Box sx={{ flex: 1, display: "flex", flexDirection: "column" }}>
        <AppBar position="static" color="transparent" elevation={0} sx={{ borderBottom: "1px solid #e5e7eb", bgcolor: "white" }}>
          <Toolbar sx={{ justifyContent: "flex-end", gap: 2 }}>
            <Typography variant="body2" color="text.secondary">{me?.email}</Typography>
            <Button size="small" onClick={() => { setToken(null); nav("/login"); }}>Sign out</Button>
          </Toolbar>
        </AppBar>
        <Box sx={{ p: 3, flex: 1 }}>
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
