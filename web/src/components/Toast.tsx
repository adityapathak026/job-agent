import { createContext, useCallback, useContext, useMemo, useState } from "react";
import { Alert, Snackbar } from "@mui/material";

type Severity = "success" | "info" | "warning" | "error";
type Toast = { id: number; message: string; severity: Severity };
const Ctx = createContext<(message: string, severity?: Severity) => void>(() => {});

/** One global toast queue; every action in the app reports its outcome through it. */
export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [queue, setQueue] = useState<Toast[]>([]);
  const push = useCallback((message: string, severity: Severity = "success") => {
    setQueue((q) => [...q, { id: Date.now() + Math.random(), message, severity }]);
  }, []);
  const current = queue[0];
  const value = useMemo(() => push, [push]);
  return (
    <Ctx.Provider value={value}>
      {children}
      <Snackbar key={current?.id} open={!!current} autoHideDuration={current?.severity === "error" ? 8000 : 4000}
        onClose={() => setQueue((q) => q.slice(1))} anchorOrigin={{ vertical: "bottom", horizontal: "right" }}>
        {current ? <Alert onClose={() => setQueue((q) => q.slice(1))} severity={current.severity} variant="standard" sx={{ boxShadow: "0 10px 30px rgba(21,23,28,.12)", minWidth: 280 }}>{current.message}</Alert> : undefined}
      </Snackbar>
    </Ctx.Provider>
  );
}

export const useToast = () => useContext(Ctx);
