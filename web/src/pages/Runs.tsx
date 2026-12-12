import { useEffect, useState } from "react";
import { Box, Chip, Stack, Table, TableBody, TableCell, TableHead, TableRow, Typography } from "@mui/material";
import { api } from "../api";

export default function Runs() {
  const [runs, setRuns] = useState<any[]>([]);
  const [sel, setSel] = useState<any>(null);
  useEffect(() => { api("/api/runs").then(setRuns); }, []);
  useEffect(() => {
    if (!sel) return;
    const id = setInterval(() => api(`/api/runs/${sel.id}`).then(setSel), sel.status === "running" ? 4000 : 60000);
    return () => clearInterval(id);
  }, [sel?.id, sel?.status]);

  return (
    <Stack spacing={2}>
      <Typography variant="h5" fontWeight={700}>Runs</Typography>
      <Table size="small">
        <TableHead><TableRow><TableCell>#</TableCell><TableCell>Started</TableCell><TableCell>Trigger</TableCell><TableCell>Status</TableCell><TableCell>Applied</TableCell><TableCell>Needs human</TableCell></TableRow></TableHead>
        <TableBody>
          {runs.map((r) => (
            <TableRow key={r.id} hover sx={{ cursor: "pointer" }} onClick={() => api(`/api/runs/${r.id}`).then(setSel)}>
              <TableCell>{r.id}</TableCell><TableCell>{new Date(r.started_at).toLocaleString()}</TableCell><TableCell>{r.trigger}</TableCell>
              <TableCell><Chip size="small" label={r.status} color={r.status === "done" ? "success" : r.status === "running" ? "info" : "warning"} /></TableCell>
              <TableCell>{r.counts?.applied ?? 0}</TableCell><TableCell>{r.counts?.needs_human ?? 0}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
      {sel && (
        <Box>
          <Typography variant="h6">Run #{sel.id} · {sel.status}</Typography>
          <Typography component="pre" variant="body2" sx={{ whiteSpace: "pre-wrap", fontFamily: "ui-monospace, monospace", bgcolor: "#fff", p: 2, border: "1px solid #eee", borderRadius: 2 }}>{sel.report}</Typography>
          <Typography variant="subtitle2" sx={{ mt: 2 }}>Log</Typography>
          <Typography component="pre" variant="caption" sx={{ whiteSpace: "pre-wrap", fontFamily: "ui-monospace, monospace", bgcolor: "#111", color: "#ddd", p: 2, borderRadius: 2, maxHeight: 480, overflow: "auto" }}>{sel.log || "(empty)"}</Typography>
        </Box>
      )}
    </Stack>
  );
}
