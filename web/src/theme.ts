import { alpha, createTheme } from "@mui/material/styles";

/** Design tokens. Warm paper neutrals, ink text, one "signal" accent for the agent,
 *  amber for things that need the human. Display face Bricolage Grotesque, body Figtree,
 *  JetBrains Mono for anything numeric or machine-generated. */
export const tokens = {
  paper: "#F7F6F2",
  surface: "#FFFFFF",
  surfaceAlt: "#FBFAF7",
  line: "#E7E4DD",
  lineStrong: "#D5D1C7",
  ink: "#15171C",
  ink2: "#4B5059",
  ink3: "#7C818B",
  signal: "#0E7C66",
  signalSoft: "#E3F3EE",
  amber: "#B45309",
  amberSoft: "#FDF1DF",
  rose: "#B42318",
  roseSoft: "#FDE9E7",
  sky: "#1D5FBF",
  skySoft: "#E6EEFB",
  violet: "#6D4ACB",
  violetSoft: "#EEE9FB",
};

export const fonts = {
  display: '"Bricolage Grotesque", "Figtree", ui-sans-serif, system-ui, sans-serif',
  body: '"Figtree", ui-sans-serif, system-ui, sans-serif',
  mono: '"JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, monospace',
};

export const theme = createTheme({
  palette: {
    mode: "light",
    primary: { main: tokens.ink, contrastText: "#fff" },
    secondary: { main: tokens.signal, contrastText: "#fff" },
    success: { main: tokens.signal, light: tokens.signalSoft, contrastText: "#fff" },
    warning: { main: tokens.amber, light: tokens.amberSoft, contrastText: "#fff" },
    error: { main: tokens.rose, light: tokens.roseSoft, contrastText: "#fff" },
    info: { main: tokens.sky, light: tokens.skySoft, contrastText: "#fff" },
    background: { default: tokens.paper, paper: tokens.surface },
    text: { primary: tokens.ink, secondary: tokens.ink2, disabled: tokens.ink3 },
    divider: tokens.line,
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
    caption: { fontSize: "0.75rem", color: tokens.ink3 },
    overline: { fontSize: "0.6875rem", letterSpacing: "0.08em", fontWeight: 600, color: tokens.ink3 },
    button: { textTransform: "none", fontWeight: 600, letterSpacing: 0 },
  },
  components: {
    MuiCssBaseline: {
      styleOverrides: {
        body: { backgroundColor: tokens.paper, WebkitFontSmoothing: "antialiased" },
        "@keyframes pulse": { "0%": { boxShadow: `0 0 0 0 ${alpha(tokens.signal, 0.45)}` }, "70%": { boxShadow: `0 0 0 8px ${alpha(tokens.signal, 0)}` }, "100%": { boxShadow: `0 0 0 0 ${alpha(tokens.signal, 0)}` } },
        "@keyframes rise": { from: { opacity: 0, transform: "translateY(6px)" }, to: { opacity: 1, transform: "none" } },
        "@keyframes shimmer": { from: { backgroundPosition: "-400px 0" }, to: { backgroundPosition: "400px 0" } },
        "::selection": { background: alpha(tokens.signal, 0.2) },
      },
    },
    MuiPaper: { defaultProps: { elevation: 0 }, styleOverrides: { root: { backgroundImage: "none" }, outlined: { borderColor: tokens.line } } },
    MuiCard: {
      defaultProps: { variant: "outlined" },
      styleOverrides: { root: { borderColor: tokens.line, transition: "box-shadow .18s ease, border-color .18s ease, transform .18s ease" } },
    },
    MuiCardContent: { styleOverrides: { root: { padding: 20, "&:last-child": { paddingBottom: 20 } } } },
    MuiButton: {
      defaultProps: { disableElevation: true },
      styleOverrides: {
        root: { borderRadius: 9, paddingInline: 14, minHeight: 36, transition: "transform .12s ease, background-color .15s ease, box-shadow .15s ease", "&:active": { transform: "translateY(1px)" } },
        sizeSmall: { minHeight: 30, paddingInline: 10, fontSize: "0.8125rem" },
        containedPrimary: { "&:hover": { backgroundColor: "#2B2F37" } },
        outlined: { borderColor: tokens.lineStrong, backgroundColor: tokens.surface, "&:hover": { borderColor: tokens.ink3, backgroundColor: tokens.surfaceAlt } },
        text: { "&:hover": { backgroundColor: alpha(tokens.ink, 0.05) } },
      },
    },
    MuiIconButton: { styleOverrides: { root: { borderRadius: 9 } } },
    MuiChip: {
      styleOverrides: {
        root: { borderRadius: 7, fontWeight: 600, fontSize: "0.75rem", height: 24 },
        sizeSmall: { height: 22, fontSize: "0.7rem" },
        outlined: { borderColor: tokens.line, backgroundColor: tokens.surface },
        label: { paddingInline: 8 },
      },
    },
    MuiTextField: { defaultProps: { size: "small" } },
    MuiOutlinedInput: {
      styleOverrides: {
        root: { borderRadius: 9, backgroundColor: tokens.surface, "& fieldset": { borderColor: tokens.line }, "&:hover fieldset": { borderColor: tokens.lineStrong }, "&.Mui-focused fieldset": { borderWidth: 1.5, borderColor: tokens.ink } },
        input: { paddingBlock: 9 },
      },
    },
    MuiInputLabel: { styleOverrides: { root: { fontSize: "0.875rem" } } },
    MuiTableCell: { styleOverrides: { root: { borderBottomColor: tokens.line, paddingBlock: 10 }, head: { fontSize: "0.72rem", letterSpacing: "0.06em", textTransform: "uppercase", color: tokens.ink3, fontWeight: 600, backgroundColor: tokens.surfaceAlt } } },
    MuiTableRow: { styleOverrides: { root: { "&.MuiTableRow-hover:hover": { backgroundColor: tokens.surfaceAlt } } } },
    MuiTooltip: { defaultProps: { arrow: true, enterDelay: 400 }, styleOverrides: { tooltip: { backgroundColor: tokens.ink, fontSize: "0.75rem", borderRadius: 8, padding: "6px 10px" }, arrow: { color: tokens.ink } } },
    MuiAlert: { styleOverrides: { root: { borderRadius: 10, border: "1px solid transparent" }, standardInfo: { backgroundColor: tokens.skySoft, borderColor: alpha(tokens.sky, 0.2), color: tokens.ink }, standardSuccess: { backgroundColor: tokens.signalSoft, borderColor: alpha(tokens.signal, 0.25), color: tokens.ink }, standardWarning: { backgroundColor: tokens.amberSoft, borderColor: alpha(tokens.amber, 0.25), color: tokens.ink }, standardError: { backgroundColor: tokens.roseSoft, borderColor: alpha(tokens.rose, 0.25), color: tokens.ink } } },
    MuiDialog: { styleOverrides: { paper: { borderRadius: 16, border: `1px solid ${tokens.line}` } } },
    MuiDrawer: { styleOverrides: { paper: { borderColor: tokens.line } } },
    MuiLinearProgress: { styleOverrides: { root: { borderRadius: 999, height: 6, backgroundColor: alpha(tokens.signal, 0.12) }, bar: { borderRadius: 999, backgroundColor: tokens.signal } } },
    MuiSwitch: { styleOverrides: { root: { padding: 7 }, track: { borderRadius: 999 }, switchBase: { "&.Mui-checked + .MuiSwitch-track": { backgroundColor: tokens.signal, opacity: 1 }, "&.Mui-checked .MuiSwitch-thumb": { color: "#fff" } } } },
    MuiTabs: { styleOverrides: { indicator: { height: 2, backgroundColor: tokens.ink } } },
    MuiTab: { styleOverrides: { root: { minHeight: 40, paddingInline: 12, "&.Mui-selected": { color: tokens.ink } } } },
    MuiListItemButton: { styleOverrides: { root: { borderRadius: 9 } } },
    MuiMenuItem: { styleOverrides: { root: { borderRadius: 7, marginInline: 4, fontSize: "0.875rem" } } },
    MuiSelect: { styleOverrides: { select: { paddingBlock: 9 } } },
  },
});
