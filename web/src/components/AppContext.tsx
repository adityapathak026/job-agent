import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { api } from "../api";

/** Shared, periodically refreshed state: the summary (agent status, counts) and open tasks.
 *  Pages read from here instead of each polling on their own. */
type Ctx = { summary: any; tasks: any[]; me: any; refresh: () => Promise<void>; loading: boolean };
const C = createContext<Ctx>({ summary: null, tasks: [], me: null, refresh: async () => {}, loading: true });

export function AppProvider({ children }: { children: React.ReactNode }) {
  const [summary, setSummary] = useState<any>(null);
  const [tasks, setTasks] = useState<any[]>([]);
  const [me, setMe] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const timer = useRef<number | null>(null);
  const refresh = useCallback(async () => {
    try {
      const [s, t] = await Promise.all([api("/api/summary"), api("/api/tasks")]);
      setSummary(s); setTasks(t);
    } catch { /* 401 handled by api(); other errors keep the last good state */ }
    finally { setLoading(false); }
  }, []);
  useEffect(() => {
    api("/api/auth/me").then(setMe).catch(() => {});
    refresh();
    const tick = () => { refresh(); timer.current = window.setTimeout(tick, summary?.running ? 5000 : 15000); };
    timer.current = window.setTimeout(tick, summary?.running ? 5000 : 15000);
    return () => { if (timer.current) clearTimeout(timer.current); };
  }, [refresh, summary?.running]);
  return <C.Provider value={{ summary, tasks, me, refresh, loading }}>{children}</C.Provider>;
}

export const useApp = () => useContext(C);
