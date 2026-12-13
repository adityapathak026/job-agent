import { ReactNode } from "react";
import { Box, Card, CardContent, Chip, Skeleton, Stack, Tooltip, Typography } from "@mui/material";
import { alpha } from "@mui/material/styles";
import { fonts, tokens } from "../theme";

/* ---------- status vocabulary: one place, used by chips, kanban, timeline ---------- */
export const STATUS_META: Record<string, { label: string; color: string; soft: string; group: "queue" | "live" | "done" | "closed" }> = {
  discovered:   { label: "Discovered",   color: tokens.ink3,   soft: "#F0EFEA",        group: "queue" },
  shortlisted:  { label: "Shortlisted",  color: tokens.sky,    soft: tokens.skySoft,   group: "queue" },
  applying:     { label: "Applying",     color: tokens.sky,    soft: tokens.skySoft,   group: "queue" },
  needs_human:  { label: "Needs you",    color: tokens.amber,  soft: tokens.amberSoft, group: "queue" },
  applied:      { label: "Applied",      color: tokens.signal, soft: tokens.signalSoft, group: "live" },
  incomplete:   { label: "Unconfirmed",  color: tokens.amber,  soft: tokens.amberSoft, group: "live" },
  screening:    { label: "Screening",    color: tokens.violet, soft: tokens.violetSoft, group: "live" },
  interviewing: { label: "Interviewing", color: tokens.violet, soft: tokens.violetSoft, group: "live" },
  offer:        { label: "Offer",        color: tokens.signal, soft: tokens.signalSoft, group: "done" },
  rejected:     { label: "Rejected",     color: tokens.rose,   soft: tokens.roseSoft,  group: "closed" },
  skipped:      { label: "Skipped",      color: tokens.ink3,   soft: "#F0EFEA",        group: "closed" },
  expired:      { label: "Expired",      color: tokens.ink3,   soft: "#F0EFEA",        group: "closed" },
};
export const statusMeta = (s: string) => STATUS_META[s] || { label: s, color: tokens.ink3, soft: "#F0EFEA", group: "closed" as const };

export function StatusChip({ status, size = "small" }: { status: string; size?: "small" | "medium" }) {
  const m = statusMeta(status);
  return <Chip size={size} label={m.label} sx={{ bgcolor: m.soft, color: m.color, border: `1px solid ${alpha(m.color, 0.25)}`, fontWeight: 600 }} />;
}

export const SOURCE_LABEL: Record<string, string> = { linkedin: "LinkedIn", naukri: "Naukri", shine: "Shine", indeed: "Indeed", wellfound: "Wellfound", greenhouse: "Greenhouse", lever: "Lever", ashby: "Ashby", email: "E-mail thread" };
export const sourceLabel = (s: string) => SOURCE_LABEL[s] || s;

/* ---------- layout primitives ---------- */
export function PageHeader({ title, subtitle, actions, eyebrow }: { title: ReactNode; subtitle?: ReactNode; actions?: ReactNode; eyebrow?: ReactNode }) {
  return (
    <Stack direction={{ xs: "column", sm: "row" }} spacing={2} alignItems={{ sm: "flex-end" }} justifyContent="space-between" sx={{ mb: 3, animation: "rise .35s ease both" }}>
      <Box>
        {eyebrow && <Typography variant="overline" display="block" sx={{ mb: 0.5 }}>{eyebrow}</Typography>}
        <Typography variant="h3" component="h1">{title}</Typography>
        {subtitle && <Typography variant="body2" color="text.secondary" sx={{ mt: 0.5, maxWidth: 720 }}>{subtitle}</Typography>}
      </Box>
      {actions && <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap" useFlexGap>{actions}</Stack>}
    </Stack>
  );
}

export function Panel({ title, caption, actions, children, sx, dense, id }: { title?: ReactNode; caption?: ReactNode; actions?: ReactNode; children: ReactNode; sx?: any; dense?: boolean; id?: string }) {
  return (
    <Card id={id} sx={{ overflow: "visible", ...sx }}>
      <CardContent sx={{ p: dense ? 2 : 2.5, "&:last-child": { pb: dense ? 2 : 2.5 } }}>
        {(title || actions) && (
          <Stack direction="row" alignItems="flex-start" justifyContent="space-between" spacing={2} sx={{ mb: 1.5 }}>
            <Box>
              {title && <Typography variant="h6">{title}</Typography>}
              {caption && <Typography variant="body2" color="text.secondary">{caption}</Typography>}
            </Box>
            {actions && <Stack direction="row" spacing={1} alignItems="center">{actions}</Stack>}
          </Stack>
        )}
        {children}
      </CardContent>
    </Card>
  );
}

export function Stat({ label, value, hint, accent, icon, onClick }: { label: string; value: ReactNode; hint?: ReactNode; accent?: string; icon?: ReactNode; onClick?: () => void }) {
  return (
    <Card onClick={onClick} sx={{ height: "100%", cursor: onClick ? "pointer" : "default", "&:hover": onClick ? { borderColor: tokens.lineStrong, boxShadow: "0 6px 20px rgba(21,23,28,.06)", transform: "translateY(-1px)" } : {} }}>
      <CardContent sx={{ p: 2.25, "&:last-child": { pb: 2.25 } }}>
        <Stack direction="row" justifyContent="space-between" alignItems="flex-start">
          <Typography variant="overline">{label}</Typography>
          {icon && <Box sx={{ color: accent || tokens.ink3, display: "flex" }}>{icon}</Box>}
        </Stack>
        <Typography sx={{ fontFamily: fonts.display, fontSize: "2rem", fontWeight: 600, letterSpacing: "-0.03em", lineHeight: 1.1, mt: 0.5, color: accent || tokens.ink }}>{value}</Typography>
        {hint && <Typography variant="caption" sx={{ display: "block", mt: 0.5 }}>{hint}</Typography>}
      </CardContent>
    </Card>
  );
}

export function EmptyState({ icon, title, body, action }: { icon?: ReactNode; title: string; body?: ReactNode; action?: ReactNode }) {
  return (
    <Box sx={{ textAlign: "center", py: 6, px: 2, border: `1px dashed ${tokens.lineStrong}`, borderRadius: 3, bgcolor: tokens.surfaceAlt }}>
      {icon && <Box sx={{ color: tokens.ink3, mb: 1, "& svg": { fontSize: 34 } }}>{icon}</Box>}
      <Typography variant="h6">{title}</Typography>
      {body && <Typography variant="body2" color="text.secondary" sx={{ mt: 0.5, maxWidth: 440, mx: "auto" }}>{body}</Typography>}
      {action && <Box sx={{ mt: 2 }}>{action}</Box>}
    </Box>
  );
}

export function Mono({ children, sx }: { children: ReactNode; sx?: any }) {
  return <Box component="span" sx={{ fontFamily: fonts.mono, fontSize: "0.8em", ...sx }}>{children}</Box>;
}

export function Dot({ color, pulse }: { color: string; pulse?: boolean }) {
  return <Box component="span" sx={{ display: "inline-block", width: 8, height: 8, borderRadius: "50%", bgcolor: color, animation: pulse ? "pulse 1.6s ease-out infinite" : "none", flexShrink: 0 }} />;
}

/* ---------- score ring: the match score with its explanation on hover ---------- */
export function ScoreRing({ score, size = 40, why, breakdown }: { score: number | null | undefined; size?: number; why?: string; breakdown?: Record<string, any> }) {
  const r = (size - 6) / 2, c = 2 * Math.PI * r;
  const v = score == null ? 0 : Math.max(0, Math.min(100, score));
  const color = score == null ? tokens.ink3 : v >= 75 ? tokens.signal : v >= 60 ? tokens.sky : v >= 40 ? tokens.amber : tokens.rose;
  const tip = score == null ? "Not scored yet: no model tier was available. The agent never guesses a score." :
    <Box><b>Match {v}/100</b>{why && <Box sx={{ mt: 0.5 }}>{why}</Box>}{breakdown && Object.keys(breakdown).length > 0 && <Box sx={{ mt: 0.5, opacity: 0.8 }}>{Object.entries(breakdown).map(([k, val]) => `${k} ${val}`).join(" · ")}</Box>}</Box>;
  return (
    <Tooltip title={tip}>
      <Box sx={{ position: "relative", width: size, height: size, flexShrink: 0 }}>
        <svg width={size} height={size} style={{ transform: "rotate(-90deg)" }}>
          <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke={tokens.line} strokeWidth={3} />
          <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke={color} strokeWidth={3} strokeLinecap="round" strokeDasharray={`${(v / 100) * c} ${c}`} style={{ transition: "stroke-dasharray .6s ease" }} />
        </svg>
        <Box sx={{ position: "absolute", inset: 0, display: "grid", placeItems: "center", fontFamily: fonts.mono, fontSize: size * 0.3, fontWeight: 500, color: score == null ? tokens.ink3 : tokens.ink }}>{score == null ? "–" : v}</Box>
      </Box>
    </Tooltip>
  );
}

/* ---------- skeletons ---------- */
export function SkeletonRows({ rows = 5, height = 44 }: { rows?: number; height?: number }) {
  return <Stack spacing={1}>{Array.from({ length: rows }).map((_, i) => <Skeleton key={i} variant="rounded" height={height} sx={{ borderRadius: 2, opacity: 1 - i * 0.12 }} />)}</Stack>;
}
export function SkeletonStats({ n = 4 }: { n?: number }) {
  return <Stack direction="row" spacing={2}>{Array.from({ length: n }).map((_, i) => <Skeleton key={i} variant="rounded" height={96} sx={{ flex: 1, borderRadius: 3 }} />)}</Stack>;
}

/* ---------- time ---------- */
export function timeAgo(iso?: string | null): string {
  if (!iso) return "";
  const d = new Date(iso); const s = (Date.now() - d.getTime()) / 1000;
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  if (s < 86400 * 7) return `${Math.floor(s / 86400)} d ago`;
  return d.toLocaleDateString(undefined, { day: "numeric", month: "short" });
}
export function TimeAgo({ iso, sx }: { iso?: string | null; sx?: any }) {
  if (!iso) return null;
  return <Tooltip title={new Date(iso).toLocaleString()}><Typography component="span" variant="caption" sx={sx}>{timeAgo(iso)}</Typography></Tooltip>;
}

export function KeyValue({ items }: { items: [ReactNode, ReactNode][] }) {
  return (
    <Box sx={{ display: "grid", gridTemplateColumns: "max-content 1fr", columnGap: 2, rowGap: 0.75 }}>
      {items.filter(([, v]) => v !== undefined && v !== null && v !== "").map(([k, v], i) => (
        <Box key={i} sx={{ display: "contents" }}>
          <Typography variant="caption" sx={{ pt: 0.25 }}>{k}</Typography>
          <Typography variant="body2" sx={{ wordBreak: "break-word" }}>{v}</Typography>
        </Box>
      ))}
    </Box>
  );
}
