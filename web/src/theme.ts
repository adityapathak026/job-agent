import { alpha, createTheme } from "@mui/material/styles";

/** Two palettes, one token vocabulary. Components only ever reference `tokens.*`, which are
 *  CSS variables, so a mode switch is a single attribute flip and never a re-render storm.
 *  MUI's own palette gets the real hex values for the active mode. */
export const PALETTES = {
  light: {
    paper: "#F7F6F2", surface: "#FFFFFF", surfaceAlt: "#FBFAF7", muted: "#F0EFEA",
    line: "#E7E4DD", lineStrong: "#D5D1C7",
    ink: "#15171C", ink2: "#4B5059", ink3: "#7C818B",
    inverse: "#15171C", inverseText: "#FFFFFF",
    code: "#15171C", codeText: "#D7DAE0",
    signal: "#0E7C66", signalSoft: "#E3F3EE",
    amber: "#B45309", amberSoft: "#FDF1DF",
    rose: "#B42318", roseSoft: "#FDE9E7",
    sky: "#1D5FBF", skySoft: "#E6EEFB",
    violet: "#6D4ACB", violetSoft: "#EEE9FB",
    seriesA: "#2457C5", seriesB: "#0B8F72",   // validated on #FFFFFF
  },
  dark: {
    paper: "#121417", surface: "#1A1D22", surfaceAlt: "#16191E", muted: "#22262D",
    line: "#2A2E36", lineStrong: "#3A3F49",
    ink: "#ECEDEF", ink2: "#B3B8C2", ink3: "#7F8591",
    inverse: "#ECEDEF", inverseText: "#15171C",
    code: "#0D0F12", codeText: "#C9CDD5",
    signal: "#2FB58F", signalSoft: "#12332B",
    amber: "#E0A04A", amberSoft: "#3A2A14",
    rose: "#F07070", roseSoft: "#3A1C1A",
    sky: "#6AA2F5", skySoft: "#17243A",
    violet: "#A58BF2", violetSoft: "#271F3C",
    seriesA: "#5B8DEF", seriesB: "#2FB58F",   // validated on #1A1D22
  },
} as const;
export type Mode = keyof typeof PALETTES;
type Key = keyof typeof PALETTES.light;

export const tokens = Object.fromEntries(Object.keys(PALETTES.light).map((k) => [k, `var(--ja-${k})`])) as Record<Key, string>;
/** Translucent version of a token (CSS variables cannot go through MUI's alpha()). */
export const mix = (color: string, pct: number) => `color-mix(in srgb, ${color} ${pct}%, transparent)`;

export const fonts = {
  display: '"Bricolage Grotesque", "Figtree", ui-sans-serif, system-ui, sans-serif',
  body: '"Figtree", ui-sans-serif, system-ui, sans-serif',
  mono: '"JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, monospace',
};

export function makeTheme(mode: Mode) {
  const p = PALETTES[mode];
  const vars = Object.fromEntries(Object.entries(p).map(([k, v]) => [`--ja-${k}`, v]));
  return createTheme({
    palette: {
      mode,
      primary: { main: p.ink, contrastText: p.inverseText },
      secondary: { main: p.signal, contrastText: "#fff" },
      success: { main: p.signal, light: p.signalSoft, contrastText: "#fff" },
      warning: { main: p.amber, light: p.amberSoft, contrastText: "#fff" },
      error: { main: p.rose, light: p.roseSoft, contrastText: "#fff" },
      info: { main: p.sky, light: p.skySoft, contrastText: "#fff" },
      background: { default: p.paper, paper: p.surface },
      text: { primary: p.ink, secondary: p.ink2, disabled: p.ink3 },
      divider: p.line,
    },
    shape: { borderRadius: 12 },
    typography: {
      fontFamily: fonts.body,
      h1: { fontFamily: fonts.display, fontWeight: 600, letterSpacing: "-0.02em" },
      h2: { fontFamily: fonts.display, fontWeight: 600, letterSpacing: "-0.02em" },
      h3: { fontFamily: fonts.display, fontWeight: 600, letterSpacing: "-0.02em", fontSize: "1.75rem" },
      h4: { fontFamily: fonts.display, fontWeight: 600, letterSpacing: "-0.02em", fontSize: "1.4rem" },
      h5: { fontFamily: fonts.display, fontWeight: 600, letterSpacing: "-0.015em", fontSize: "1.15rem" },
      h6: { fontFamily: fonts.display, fontWeight: 600, fontSize: "1rem" },
      subtitle1: { fontWeight: 600 },
      subtitle2: { fontWeight: 600, fontSize: "0.8125rem" },
      body2: { fontSize: "0.875rem", lineHeight: 1.55 },
      caption: { fontSize: "0.75rem", color: p.ink3 },
      overline: { fontSize: "0.6875rem", letterSpacing: "0.08em", fontWeight: 600, color: p.ink3 },
      button: { textTransform: "none", fontWeight: 600, letterSpacing: 0 },
    },
    components: {
      MuiCssBaseline: {
        styleOverrides: {
          ":root": { ...vars, colorScheme: mode },
          body: { backgroundColor: p.paper, WebkitFontSmoothing: "antialiased", transition: "background-color .2s ease" },
          "@keyframes pulse": { "0%": { boxShadow: `0 0 0 0 ${alpha(p.signal, 0.45)}` }, "70%": { boxShadow: `0 0 0 8px ${alpha(p.signal, 0)}` }, "100%": { boxShadow: `0 0 0 0 ${alpha(p.signal, 0)}` } },
          "@keyframes rise": { from: { opacity: 0, transform: "translateY(6px)" }, to: { opacity: 1, transform: "none" } },
          "::selection": { background: alpha(p.signal, 0.25) },
        },
      },
      MuiPaper: { defaultProps: { elevation: 0 }, styleOverrides: { root: { backgroundImage: "none" }, outlined: { borderColor: p.line } } },
      MuiCard: { defaultProps: { variant: "outlined" }, styleOverrides: { root: { borderColor: p.line, transition: "box-shadow .18s ease, border-color .18s ease, transform .18s ease" } } },
      MuiCardContent: { styleOverrides: { root: { padding: 20, "&:last-child": { paddingBottom: 20 } } } },
      MuiButton: {
        defaultProps: { disableElevation: true },
        styleOverrides: {
          root: { borderRadius: 9, paddingInline: 14, minHeight: 36, transition: "transform .12s ease, background-color .15s ease, box-shadow .15s ease", "&:active": { transform: "translateY(1px)" } },
          sizeSmall: { minHeight: 30, paddingInline: 10, fontSize: "0.8125rem" },
          containedPrimary: { "&:hover": { backgroundColor: mode === "light" ? "#2B2F37" : "#D7DAE0" } },
          outlined: { borderColor: p.lineStrong, backgroundColor: p.surface, "&:hover": { borderColor: p.ink3, backgroundColor: p.surfaceAlt } },
          text: { "&:hover": { backgroundColor: alpha(p.ink, 0.06) } },
        },
      },
      MuiIconButton: { styleOverrides: { root: { borderRadius: 9 } } },
      MuiChip: { styleOverrides: { root: { borderRadius: 7, fontWeight: 600, fontSize: "0.75rem", height: 24 }, sizeSmall: { height: 22, fontSize: "0.7rem" }, outlined: { borderColor: p.line, backgroundColor: p.surface }, label: { paddingInline: 8 } } },
      MuiTextField: { defaultProps: { size: "small" } },
      MuiOutlinedInput: { styleOverrides: { root: { borderRadius: 9, backgroundColor: p.surface, "& fieldset": { borderColor: p.line }, "&:hover fieldset": { borderColor: p.lineStrong }, "&.Mui-focused fieldset": { borderWidth: 1.5, borderColor: p.ink } }, input: { paddingBlock: 9 } } },
      MuiInputLabel: { styleOverrides: { root: { fontSize: "0.875rem" } } },
      MuiTableCell: { styleOverrides: { root: { borderBottomColor: p.line, paddingBlock: 10 }, head: { fontSize: "0.72rem", letterSpacing: "0.06em", textTransform: "uppercase", color: p.ink3, fontWeight: 600, backgroundColor: p.surfaceAlt } } },
      MuiTableRow: { styleOverrides: { root: { "&.MuiTableRow-hover:hover": { backgroundColor: p.surfaceAlt } } } },
      MuiTooltip: { defaultProps: { arrow: true, enterDelay: 400 }, styleOverrides: { tooltip: { backgroundColor: p.inverse, color: p.inverseText, fontSize: "0.75rem", borderRadius: 8, padding: "6px 10px" }, arrow: { color: p.inverse } } },
      MuiAlert: { styleOverrides: { root: { borderRadius: 10, border: "1px solid transparent" }, standardInfo: { backgroundColor: p.skySoft, borderColor: alpha(p.sky, 0.3), color: p.ink }, standardSuccess: { backgroundColor: p.signalSoft, borderColor: alpha(p.signal, 0.3), color: p.ink }, standardWarning: { backgroundColor: p.amberSoft, borderColor: alpha(p.amber, 0.3), color: p.ink }, standardError: { backgroundColor: p.roseSoft, borderColor: alpha(p.rose, 0.3), color: p.ink } } },
      MuiDialog: { styleOverrides: { paper: { borderRadius: 16, border: `1px solid ${p.line}` } } },
      MuiDrawer: { styleOverrides: { paper: { borderColor: p.line, backgroundImage: "none" } } },
      MuiLinearProgress: { styleOverrides: { root: { borderRadius: 999, height: 6, backgroundColor: alpha(p.signal, 0.15) }, bar: { borderRadius: 999, backgroundColor: p.signal } } },
      MuiSwitch: { styleOverrides: { root: { padding: 7 }, track: { borderRadius: 999 }, switchBase: { "&.Mui-checked + .MuiSwitch-track": { backgroundColor: p.signal, opacity: 1 }, "&.Mui-checked .MuiSwitch-thumb": { color: "#fff" } } } },
      MuiTabs: { styleOverrides: { indicator: { height: 2, backgroundColor: p.ink } } },
      MuiTab: { styleOverrides: { root: { minHeight: 40, paddingInline: 12, "&.Mui-selected": { color: p.ink } } } },
      MuiListItemButton: { styleOverrides: { root: { borderRadius: 9 } } },
      MuiMenuItem: { styleOverrides: { root: { borderRadius: 7, marginInline: 4, fontSize: "0.875rem" } } },
      MuiMenu: { styleOverrides: { paper: { border: `1px solid ${p.line}`, boxShadow: mode === "light" ? "0 12px 32px rgba(21,23,28,.12)" : "0 12px 32px rgba(0,0,0,.5)" } } },
      MuiSelect: { styleOverrides: { select: { paddingBlock: 9 } } },
      MuiToggleButton: { styleOverrides: { root: { borderColor: p.line, color: p.ink2, "&.Mui-selected": { backgroundColor: p.muted, color: p.ink } } } },
      MuiSkeleton: { styleOverrides: { root: { backgroundColor: p.muted } } },
    },
  });
}

/** Kept for any import that still expects a static theme (light). */
export const theme = makeTheme("light");
