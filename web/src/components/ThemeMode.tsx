import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { CssBaseline, ThemeProvider } from "@mui/material";
import { Mode, makeTheme } from "../theme";

export type Preference = "light" | "dark" | "system";
const KEY = "job-agent-theme";
const Ctx = createContext<{ mode: Preference; resolved: Mode; setMode: (m: Preference) => void; cycle: () => void }>({ mode: "system", resolved: "light", setMode: () => {}, cycle: () => {} });

/** Light, dark, or follow the OS. The choice is kept per browser; the resolved mode is written
 *  to <html data-theme> so CSS and the MUI theme agree. */
export function ThemeModeProvider({ children }: { children: React.ReactNode }) {
  const [mode, setModeState] = useState<Preference>(() => (localStorage.getItem(KEY) as Preference) || "system");
  const [system, setSystem] = useState<Mode>(() => (window.matchMedia?.("(prefers-color-scheme: dark)").matches ? "dark" : "light"));
  useEffect(() => {
    const mq = window.matchMedia?.("(prefers-color-scheme: dark)");
    if (!mq) return;
    const on = (e: MediaQueryListEvent) => setSystem(e.matches ? "dark" : "light");
    mq.addEventListener("change", on);
    return () => mq.removeEventListener("change", on);
  }, []);
  const resolved: Mode = mode === "system" ? system : mode;
  useEffect(() => { document.documentElement.dataset.theme = resolved; }, [resolved]);
  const setMode = useCallback((m: Preference) => { setModeState(m); localStorage.setItem(KEY, m); }, []);
  const cycle = useCallback(() => setMode(mode === "light" ? "dark" : mode === "dark" ? "system" : "light"), [mode, setMode]);
  const theme = useMemo(() => makeTheme(resolved), [resolved]);
  return (
    <Ctx.Provider value={{ mode, resolved, setMode, cycle }}>
      <ThemeProvider theme={theme}><CssBaseline />{children}</ThemeProvider>
    </Ctx.Provider>
  );
}

export const useThemeMode = () => useContext(Ctx);
