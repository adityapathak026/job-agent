import { useState } from "react";
import { Box, Stack, Typography } from "@mui/material";
import { fonts, tokens } from "../theme";

/** Two fixed series colours (validated for CVD separation): discovered = blue, applied = teal. */
export const SERIES = { discovered: tokens.seriesA, applied: tokens.seriesB };

type Day = { day: string; discovered: number; applied: number };

/** Grouped daily bars with a hover tooltip. Thin marks, rounded ends, recessive axis. */
export function DailyBars({ days, height = 140 }: { days: Day[]; height?: number }) {
  const [hover, setHover] = useState<number | null>(null);
  const max = Math.max(1, ...days.map((d) => Math.max(d.discovered, d.applied)));
  const w = 100 / Math.max(days.length, 1);
  const label = (d: string) => new Date(d + "T00:00:00").toLocaleDateString(undefined, { day: "numeric", month: "short" });
  return (
    <Box>
      <Stack direction="row" spacing={2} sx={{ mb: 1 }}>
        {(["discovered", "applied"] as const).map((k) => (
          <Stack key={k} direction="row" spacing={0.75} alignItems="center"><Box sx={{ width: 10, height: 10, borderRadius: 0.5, bgcolor: SERIES[k] }} /><Typography variant="caption">{k === "discovered" ? "Discovered" : "Applied"}</Typography></Stack>
        ))}
      </Stack>
      <Box sx={{ position: "relative", height, borderBottom: `1px solid ${tokens.line}` }} onMouseLeave={() => setHover(null)}>
        {days.map((d, i) => (
          <Box key={d.day} onMouseEnter={() => setHover(i)} sx={{ position: "absolute", left: `${i * w}%`, width: `${w}%`, bottom: 0, top: 0, display: "flex", alignItems: "flex-end", justifyContent: "center", gap: "2px", px: "6%", cursor: "default", bgcolor: hover === i ? tokens.surfaceAlt : "transparent", borderRadius: 1 }}>
            {(["discovered", "applied"] as const).map((k) => (
              <Box key={k} sx={{ flex: 1, maxWidth: 10, height: `${(d[k] / max) * 100}%`, minHeight: d[k] ? 3 : 0, bgcolor: SERIES[k], borderRadius: "3px 3px 0 0", transition: "height .5s cubic-bezier(.2,.8,.2,1)", opacity: hover === null || hover === i ? 1 : 0.55 }} />
            ))}
          </Box>
        ))}
        {hover !== null && days[hover] && (
          <Box sx={{ position: "absolute", bottom: "100%", left: `clamp(0%, calc(${(hover + 0.5) * w}% - 70px), calc(100% - 140px))`, mb: 0.5, bgcolor: tokens.inverse, color: tokens.inverseText, borderRadius: 1.5, px: 1.25, py: 0.75, fontSize: 12, width: 140, pointerEvents: "none", boxShadow: "0 8px 24px rgba(0,0,0,.18)" }}>
            <Box sx={{ fontWeight: 600, mb: 0.25 }}>{label(days[hover].day)}</Box>
            <Box sx={{ display: "flex", justifyContent: "space-between" }}><span>Discovered</span><Box component="span" sx={{ fontFamily: fonts.mono }}>{days[hover].discovered}</Box></Box>
            <Box sx={{ display: "flex", justifyContent: "space-between" }}><span>Applied</span><Box component="span" sx={{ fontFamily: fonts.mono }}>{days[hover].applied}</Box></Box>
          </Box>
        )}
      </Box>
      <Stack direction="row" justifyContent="space-between" sx={{ mt: 0.5 }}>
        <Typography variant="caption">{days.length ? label(days[0].day) : ""}</Typography>
        <Typography variant="caption">{days.length ? label(days[days.length - 1].day) : ""}</Typography>
      </Stack>
    </Box>
  );
}

/** Horizontal single-hue bars with the value direct-labelled: funnel stages, sources, score bands. */
export function HBars({ rows, color = SERIES.applied, onClick }: { rows: { label: string; value: number; hint?: string; key?: string }[]; color?: string; onClick?: (key: string) => void }) {
  const max = Math.max(1, ...rows.map((r) => r.value));
  return (
    <Stack spacing={1}>
      {rows.map((r) => (
        <Box key={r.key || r.label} onClick={onClick && r.key ? () => onClick(r.key!) : undefined}
          sx={{ display: "grid", gridTemplateColumns: "110px 1fr 40px", alignItems: "center", gap: 1.5, cursor: onClick ? "pointer" : "default", borderRadius: 1, px: 0.5, mx: -0.5, "&:hover": onClick ? { bgcolor: tokens.surfaceAlt } : {} }}>
          <Typography variant="body2" noWrap title={r.hint || r.label}>{r.label}</Typography>
          <Box sx={{ height: 10, bgcolor: tokens.surfaceAlt, borderRadius: 999, overflow: "hidden", border: `1px solid ${tokens.line}` }}>
            <Box sx={{ width: `${(r.value / max) * 100}%`, height: "100%", bgcolor: color, borderRadius: 999, transition: "width .6s cubic-bezier(.2,.8,.2,1)" }} />
          </Box>
          <Typography variant="body2" sx={{ fontFamily: fonts.mono, textAlign: "right" }}>{r.value}</Typography>
        </Box>
      ))}
    </Stack>
  );
}
