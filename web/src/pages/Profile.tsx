import { useEffect, useState } from "react";
import { Alert, Box, Button, Checkbox, Chip, FormControlLabel, Grid, LinearProgress, Stack, TextField, Tooltip, Typography } from "@mui/material";
import UploadFileRoundedIcon from "@mui/icons-material/UploadFileRounded";
import { api, del, post, put } from "../api";
import { mix, tokens } from "../theme";
import { useToast } from "../components/Toast";
import { PageHeader, Panel, SkeletonRows } from "../components/ui";

function Field({ label, value, onChange, type = "text", multiline = false, helper }: any) {
  return <TextField fullWidth size="small" label={label} value={value ?? ""} type={type} multiline={multiline} minRows={multiline ? 2 : undefined}
    helperText={helper} onChange={(e) => onChange(type === "number" ? (e.target.value === "" ? null : Number(e.target.value)) : e.target.value)} />;
}
function ListField({ label, value, onChange, helper }: any) {
  return <TextField fullWidth size="small" label={label} helperText={helper || "comma-separated"} value={(value || []).join(", ")}
    onChange={(e) => onChange(e.target.value.split(",").map((s: string) => s.trim()).filter(Boolean))} />;
}

export default function ProfilePage() {
  const toast = useToast();
  const [p, setP] = useState<any>(null);
  const [saved, setSaved] = useState("");
  const [missing, setMissing] = useState<string[]>([]);
  const [resumes, setResumes] = useState<any[]>([]);
  const [facts, setFacts] = useState<any[]>([]);
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);
  const load = async () => {
    const r = await api("/api/profile"); setP(r.profile); setSaved(JSON.stringify(r.profile)); setMissing(r.missing_for_autonomy);
    setResumes(await api("/api/resumes")); setFacts(await api("/api/profile/facts"));
  };
  useEffect(() => { load(); }, []);
  const set = (path: string, v: any) => {
    const next = structuredClone(p); const ks = path.split("."); let o = next;
    for (let i = 0; i < ks.length - 1; i++) o = o[ks[i]];
    o[ks[ks.length - 1]] = v; setP(next);
  };
  const save = async () => {
    setMsg("");
    try { const r = await put("/api/profile", p); setP(r.profile); setSaved(JSON.stringify(r.profile)); setMissing(r.missing_for_autonomy); toast("Profile saved"); } catch (e: any) { toast(e.message, "error"); }
  };
  const upload = async (f: File) => {
    setBusy(true); setMsg("");
    const fd = new FormData(); fd.append("file", f);
    try {
      const r = await api("/api/resumes", { method: "POST", body: fd });
      if (r.note) setMsg(r.note);
      setResumes(await api("/api/resumes"));
      if (r.chars >= 200) setMsg("Uploaded. Reading your résumé with the model — this can take up to two minutes on the free tier…");
      const pr = r.chars >= 200 ? await post(`/api/resumes/${r.id}/parse`) : { draft: null };
      if (pr.degraded) setMsg("Uploaded, but no model tier answered in time — fill the fields below by hand (or retry later).");
      if (pr.draft) {
        r.draft = pr.draft;
        const next = structuredClone(p);
        const d = r.draft;
        for (const k of ["identity", "employment", "education", "skills", "pitch"]) if (d[k]) next[k] = { ...next[k], ...Object.fromEntries(Object.entries(d[k]).filter(([, v]) => v !== null && v !== "" && !(Array.isArray(v) && !v.length))) };
        if (d.suggested_target_roles?.length && !next.preferences.target_roles.length) next.preferences.target_roles = d.suggested_target_roles;
        setP(next); setMsg((m) => (m ? m + " " : "") + "Résumé parsed — review the pre-filled fields below, then Save.");
      }
      setResumes(await api("/api/resumes"));
    } catch (e: any) { setMsg(e.message); } finally { setBusy(false); }
  };

  if (!p) return <Stack spacing={2}><PageHeader title="Profile" /><SkeletonRows rows={4} height={140} /></Stack>;
  const dirty = JSON.stringify(p) !== saved;
  const FIELDS = ["identity.full_name/email", "preferences.target_roles", "skills.core", "compensation.expected", "accepted_automation_risk"];
  const done = FIELDS.length - missing.length;
  const sa = p.screening_answers || {};
  const setSA = (k: string, v: string) => set("screening_answers", { ...sa, [k]: v });

  return (
    <Stack spacing={2}>
      <PageHeader title="Profile" subtitle={<>This is the <b>only</b> source of facts the agent may state about you on a form. Anything not here becomes a question for you instead of a guess.</>}
        actions={<Tooltip title={missing.length ? `Still needed for unattended runs: ${missing.join(", ")}` : "Ready for unattended runs"}>
          <Box sx={{ minWidth: 200 }}>
            <Stack direction="row" justifyContent="space-between"><Typography variant="caption">Ready to run</Typography><Typography variant="caption">{done}/{FIELDS.length}</Typography></Stack>
            <LinearProgress variant="determinate" value={(done / FIELDS.length) * 100} sx={{ mt: 0.5, "& .MuiLinearProgress-bar": { bgcolor: missing.length ? tokens.amber : tokens.signal } }} />
          </Box></Tooltip>} />
      {missing.length > 0 && <Alert severity="warning">Before the agent can run unattended, fill: {missing.map((m) => m.replace(/_/g, " ").replace(".", " → ")).join(", ")}.</Alert>}
      {msg && <Alert severity="info" onClose={() => setMsg("")}>{msg}</Alert>}

      <Panel title="Résumé">
        <Stack direction="row" spacing={2} alignItems="center" flexWrap="wrap" useFlexGap>
          <Button variant="outlined" component="label" disabled={busy} startIcon={<UploadFileRoundedIcon />}>{busy ? "Reading…" : "Upload PDF / DOCX"}<input hidden type="file" accept=".pdf,.docx,.txt" onChange={(e) => e.target.files?.[0] && upload(e.target.files[0])} /></Button>
          {busy && <LinearProgress sx={{ width: 160 }} />}
        </Stack>
        <Stack spacing={1} sx={{ mt: 2 }}>
          {resumes.filter((r) => !r.tailored_for).map((r) => (
            <Stack key={r.id} direction={{ xs: "column", md: "row" }} spacing={1} alignItems={{ md: "center" }} sx={{ p: 1.25, border: `1px solid ${tokens.line}`, borderRadius: 2 }}>
              <Chip label={`${r.filename}${r.is_primary ? " · primary" : ""}${r.chars < 200 ? " · no text" : ""}`} color={r.is_primary ? "primary" : "default"}
                onClick={() => post(`/api/resumes/${r.id}/primary`).then(load)} onDelete={() => del(`/api/resumes/${r.id}`).then(load)} />
              <TextField fullWidth size="small" label="Strongest for (keywords)" placeholder="e.g. react, typescript, frontend" defaultValue={r.focus || ""}
                helperText="Used to pick this version for matching postings" onBlur={(e) => e.target.value !== (r.focus || "") && api(`/api/resumes/${r.id}`, { method: "PATCH", body: JSON.stringify({ focus: e.target.value }) }).then(() => toast("Focus saved")).then(load)} />
            </Stack>
          ))}
          {resumes.some((r) => r.tailored_for) && (
            <Box sx={{ mt: 1 }}>
              <Typography variant="caption">Tailored versions generated for specific postings (also in each application's panel)</Typography>
              <Stack spacing={0.5} sx={{ mt: 0.5 }}>
                {resumes.filter((r) => r.tailored_for).map((r) => (
                  <Stack key={r.id} direction="row" spacing={1} alignItems="center">
                    <Typography variant="body2" sx={{ flex: 1 }} noWrap>{r.filename}{r.tailoring?.changes?.length ? ` · ${r.tailoring.changes.length} changes` : ""}</Typography>
                    <Button size="small" onClick={async () => { const res = await fetch(`/api/resumes/${r.id}/download`, { headers: { Authorization: `Bearer ${localStorage.getItem("job-agent-token")}` } }); window.open(URL.createObjectURL(await res.blob())); }}>Open PDF</Button>
                    <Button size="small" color="warning" onClick={() => del(`/api/resumes/${r.id}`).then(load)}>Delete</Button>
                  </Stack>
                ))}
              </Stack>
            </Box>
          )}
        </Stack>
      </Panel>

      <Panel title="Identity">
        <Grid container spacing={2}>
          <Grid item xs={12} md={4}><Field label="Full name" value={p.identity.full_name} onChange={(v: any) => set("identity.full_name", v)} /></Grid>
          <Grid item xs={12} md={4}><Field label="Email" value={p.identity.email} onChange={(v: any) => set("identity.email", v)} /></Grid>
          <Grid item xs={12} md={4}><Field label="Phone" value={p.identity.phone} onChange={(v: any) => set("identity.phone", v)} /></Grid>
          <Grid item xs={12} md={4}><Field label="Location (city)" value={p.identity.location} onChange={(v: any) => set("identity.location", v)} /></Grid>
          <Grid item xs={12} md={4}><Field label="Country" value={p.identity.country} onChange={(v: any) => set("identity.country", v)} /></Grid>
          <Grid item xs={12} md={4}><Field label="Gender (optional)" value={p.identity.gender} onChange={(v: any) => set("identity.gender", v || null)} /></Grid>
          <Grid item xs={12} md={4}><Field label="LinkedIn URL" value={p.identity.linkedin} onChange={(v: any) => set("identity.linkedin", v || null)} /></Grid>
          <Grid item xs={12} md={4}><Field label="Portfolio URL" value={p.identity.portfolio} onChange={(v: any) => set("identity.portfolio", v || null)} /></Grid>
          <Grid item xs={12} md={4}><Field label="GitHub URL" value={p.identity.github} onChange={(v: any) => set("identity.github", v || null)} /></Grid>
        </Grid>
      </Panel>

      <Panel title="Employment & compensation">
        <Grid container spacing={2}>
          <Grid item xs={12} md={3}><Field label="Current company" value={p.employment.current_company} onChange={(v: any) => set("employment.current_company", v)} /></Grid>
          <Grid item xs={12} md={3}><Field label="Current title" value={p.employment.current_title} onChange={(v: any) => set("employment.current_title", v)} /></Grid>
          <Grid item xs={6} md={2}><Field label="Total experience (yrs)" type="number" value={p.employment.total_experience_years} onChange={(v: any) => set("employment.total_experience_years", v ?? 0)} /></Grid>
          <Grid item xs={6} md={2}><Field label="Notice period (days)" type="number" value={p.employment.notice_period_days} onChange={(v: any) => set("employment.notice_period_days", v ?? 0)} /></Grid>
          <Grid item xs={12} md={2}>
            <FormControlLabel control={<Checkbox checked={!!p.employment.currently_employed} onChange={(e) => set("employment.currently_employed", e.target.checked)} />} label="Employed" />
            <FormControlLabel control={<Checkbox checked={!!p.employment.serving_notice} onChange={(e) => set("employment.serving_notice", e.target.checked)} />} label="Serving notice" />
          </Grid>
          <Grid item xs={6} md={2}><Field label={`Current (${p.compensation.unit})`} type="number" value={p.compensation.current} onChange={(v: any) => set("compensation.current", v)} /></Grid>
          <Grid item xs={6} md={2}><Field label={`Expected (${p.compensation.unit})`} type="number" value={p.compensation.expected} onChange={(v: any) => set("compensation.expected", v)} /></Grid>
          <Grid item xs={6} md={2}><Field label="Currency" value={p.compensation.currency} onChange={(v: any) => set("compensation.currency", v)} /></Grid>
          <Grid item xs={6} md={2}><Field label="Unit (LPA/annual/monthly)" value={p.compensation.unit} onChange={(v: any) => set("compensation.unit", v)} /></Grid>
          <Grid item xs={12} md={4}><Field label="Experience note (how to state it on forms)" value={p.employment.experience_note} onChange={(v: any) => set("employment.experience_note", v || null)} /></Grid>
        </Grid>
      </Panel>

      <Panel title="Education">
        <Grid container spacing={2}>
          <Grid item xs={12} md={3}><Field label="Degree" value={p.education.degree} onChange={(v: any) => set("education.degree", v)} /></Grid>
          <Grid item xs={12} md={3}><Field label="Field" value={p.education.field} onChange={(v: any) => set("education.field", v)} /></Grid>
          <Grid item xs={12} md={3}><Field label="University" value={p.education.university} onChange={(v: any) => set("education.university", v)} /></Grid>
          <Grid item xs={6} md={2}><Field label="Highest qualification" value={p.education.highest_qualification} onChange={(v: any) => set("education.highest_qualification", v)} /></Grid>
          <Grid item xs={6} md={1}><Field label="Grad year" type="number" value={p.education.graduation_year} onChange={(v: any) => set("education.graduation_year", v)} /></Grid>
        </Grid>
      </Panel>

      <Panel title="What to look for">
        <Grid container spacing={2}>
          <Grid item xs={12} md={6}><ListField label="Target roles" value={p.preferences.target_roles} onChange={(v: any) => set("preferences.target_roles", v)} helper="one search per role, e.g. Frontend Engineer, React Developer" /></Grid>
          <Grid item xs={12} md={3}><Field label="Search location" value={p.preferences.search_location} onChange={(v: any) => set("preferences.search_location", v)} helper="typed into portal location boxes" /></Grid>
          <Grid item xs={6} md={3}><ListField label="Work mode" value={p.preferences.work_mode} onChange={(v: any) => set("preferences.work_mode", v)} helper="Remote, Hybrid, On-site" /></Grid>
          <Grid item xs={6} md={2}><Field label="Posted within (days)" type="number" value={p.preferences.posted_within_days} onChange={(v: any) => set("preferences.posted_within_days", v ?? 7)} /></Grid>
          <Grid item xs={6} md={2}><Field label="Min exp filter" type="number" value={p.preferences.min_experience_filter_years} onChange={(v: any) => set("preferences.min_experience_filter_years", v ?? 0)} /></Grid>
          <Grid item xs={6} md={2}><Field label="Max exp filter" type="number" value={p.preferences.max_experience_filter_years} onChange={(v: any) => set("preferences.max_experience_filter_years", v ?? 15)} /></Grid>
          <Grid item xs={12} md={6}><FormControlLabel control={<Checkbox checked={!!p.preferences.open_to_relocation} onChange={(e) => set("preferences.open_to_relocation", e.target.checked)} />} label="Open to relocation" /></Grid>
          <Grid item xs={12} md={4}><ListField label="Core skills" value={p.skills.core} onChange={(v: any) => set("skills.core", v)} /></Grid>
          <Grid item xs={12} md={4}><ListField label="Secondary skills" value={p.skills.secondary} onChange={(v: any) => set("skills.secondary", v)} /></Grid>
          <Grid item xs={12} md={4}><ListField label="Domain" value={p.skills.domain} onChange={(v: any) => set("skills.domain", v)} /></Grid>
          <Grid item xs={12} md={6}><ListField label="Watched companies (ATS boards)" value={p.watched_companies} onChange={(v: any) => set("watched_companies", v)} helper="Greenhouse/Lever/Ashby board slugs, e.g. stripe, razorpay" /></Grid>
        </Grid>
      </Panel>

      <Panel title="Pitch (grounds every free-text answer)">
        <Grid container spacing={2}>
          <Grid item xs={12}><Field label="Headline" value={p.pitch.headline} onChange={(v: any) => set("pitch.headline", v)} /></Grid>
          <Grid item xs={12}><TextField fullWidth size="small" multiline minRows={3} label="Highlights (one per line — only true, concrete things you built)" value={(p.pitch.highlights || []).join("\n")} onChange={(e) => set("pitch.highlights", e.target.value.split("\n").filter(Boolean))} /></Grid>
          <Grid item xs={12}><Field label="Why looking" value={p.pitch.why_looking} onChange={(v: any) => set("pitch.why_looking", v)} /></Grid>
        </Grid>
      </Panel>

      <Panel title="Standard screening answers">
        <Grid container spacing={2}>
          {[["willing_to_relocate", "Willing to relocate?"], ["open_to_remote", "Open to remote?"], ["have_own_laptop", "Own laptop?"], ["requires_visa_sponsorship", "Requires visa sponsorship?"], ["authorized_to_work", "Authorized to work in your country?"], ["ready_to_start", "When can you start?"]].map(([k, l]) => (
            <Grid item xs={12} md={4} key={k}><Field label={l} value={sa[k]} onChange={(v: any) => setSA(k, v)} /></Grid>
          ))}
          {(p.skills.core || []).slice(0, 6).map((s: string) => { const k = `years_${s.toLowerCase().replace(/[^a-z0-9]+/g, "")}`; return <Grid item xs={6} md={2} key={k}><Field label={`Years with ${s}`} value={sa[k]} onChange={(v: any) => setSA(k, v)} /></Grid>; })}
        </Grid>
      </Panel>

      <Panel title="Exclusions (skip without asking)">
        <Grid container spacing={2}>
          <Grid item xs={12} md={4}><ListField label="Title words" value={p.exclusions.titles} onChange={(v: any) => set("exclusions.titles", v)} /></Grid>
          <Grid item xs={12} md={4}><ListField label="Keywords anywhere" value={p.exclusions.keywords} onChange={(v: any) => set("exclusions.keywords", v)} /></Grid>
          <Grid item xs={12} md={4}><ListField label="Companies" value={p.exclusions.companies} onChange={(v: any) => set("exclusions.companies", v)} /></Grid>
          <Grid item xs={6} md={3}><Field label="Max experience required (yrs)" type="number" value={p.exclusions.max_experience_required_years} onChange={(v: any) => set("exclusions.max_experience_required_years", v)} /></Grid>
          <Grid item xs={6} md={3}><Field label={`Min salary (${p.compensation.unit})`} type="number" value={p.exclusions.min_salary} onChange={(v: any) => set("exclusions.min_salary", v)} /></Grid>
        </Grid>
      </Panel>

      <Panel title="Learned answers">
        <Typography variant="body2" color="text.secondary" gutterBottom>Questions you answered from the "Needs you" page. Reused verbatim on future forms.</Typography>
        {facts.map((f) => <Box key={f.id} sx={{ display: "flex", gap: 1, alignItems: "center", py: .5 }}><Typography variant="body2" sx={{ flex: 1 }}>{f.question} → <b>{f.answer}</b></Typography><Button size="small" onClick={() => del(`/api/profile/facts/${f.id}`).then(load)}>remove</Button></Box>)}
        {!facts.length && <Typography variant="body2" color="text.secondary">None yet.</Typography>}
      </Panel>

      <Panel sx={{ borderColor: mix(tokens.amber, 40) }}>
        <FormControlLabel control={<Checkbox checked={!!p.accepted_automation_risk} onChange={(e) => set("accepted_automation_risk", e.target.checked)} />}
          label={<Typography variant="body2">I understand that LinkedIn, Indeed and Naukri prohibit automated applications in their terms and that my accounts may be restricted. The agent paces itself and caps applications, but it cannot remove this risk. I accept it.</Typography>} />
      </Panel>
      <Box sx={{ position: "sticky", bottom: 16, zIndex: 3, display: "flex", justifyContent: "flex-end", pointerEvents: "none" }}>
        <Stack direction="row" spacing={1} alignItems="center" sx={{ pointerEvents: "auto", bgcolor: tokens.inverse, color: tokens.inverseText, borderRadius: 999, pl: 2, pr: 0.75, py: 0.75, boxShadow: "0 12px 32px rgba(21,23,28,.25)", transform: dirty ? "none" : "translateY(80px)", opacity: dirty ? 1 : 0, transition: "all .25s cubic-bezier(.2,.8,.2,1)" }}>
          <Typography variant="body2">Unsaved changes</Typography>
          <Button size="small" sx={{ color: tokens.inverseText }} onClick={() => setP(JSON.parse(saved))}>Discard</Button>
          <Button size="small" variant="contained" onClick={save} sx={{ bgcolor: tokens.inverseText, color: tokens.inverse, "&:hover": { bgcolor: tokens.inverseText, opacity: 0.9 } }}>Save</Button>
        </Stack>
      </Box>
    </Stack>
  );
}
