import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  createJob, downloadTailoredDocx, downloadTailoredMarkdown, downloadTailoredPdf,
  fetchJob, fetchJobs, fetchModelConfig, fetchResume, fetchStats,
  patchJob, saveModelConfig, scoreJob, tailorJob, uploadResume,
} from "./api.js";

/* ── Markdown renderer (no external dep) ── */
function inlineMd(text) {
  // Handle **bold**, *italic*, `code` inline
  const tokens = [];
  const pattern = /(\*\*([^*\n]+)\*\*|\*([^*\n]+)\*|`([^`\n]+)`)/g;
  let lastIndex = 0;
  let match;
  let key = 0;
  while ((match = pattern.exec(text)) !== null) {
    if (match.index > lastIndex) tokens.push(text.slice(lastIndex, match.index));
    if (match[2]) tokens.push(<strong key={key++}>{match[2]}</strong>);
    else if (match[3]) tokens.push(<em key={key++}>{match[3]}</em>);
    else if (match[4]) tokens.push(<code key={key++} className="jd-code">{match[4]}</code>);
    lastIndex = match.index + match[0].length;
  }
  if (lastIndex < text.length) tokens.push(text.slice(lastIndex));
  return tokens.length === 0 ? text : tokens;
}

function renderJD(text) {
  if (!text) return null;
  const lines = text.split('\n');
  const out = [];
  let i = 0;
  let k = 0;

  while (i < lines.length) {
    const raw = lines[i];
    const line = raw.trim();

    if (!line) { i++; continue; }

    // Headings
    if (line.startsWith('### ')) {
      out.push(<h5 key={k++} className="jd-h3">{inlineMd(line.slice(4))}</h5>);
      i++; continue;
    }
    if (line.startsWith('## ')) {
      out.push(<h4 key={k++} className="jd-h2">{inlineMd(line.slice(3))}</h4>);
      i++; continue;
    }
    if (line.startsWith('# ')) {
      out.push(<h3 key={k++} className="jd-h1">{inlineMd(line.slice(2))}</h3>);
      i++; continue;
    }
    // Horizontal rule
    if (/^[-*_]{3,}$/.test(line)) {
      out.push(<hr key={k++} className="jd-hr" />);
      i++; continue;
    }
    // Bullet list
    if (/^[-*•+] /.test(line)) {
      const items = [];
      while (i < lines.length && /^[-*•+] /.test(lines[i].trim())) {
        items.push(<li key={i}>{inlineMd(lines[i].trim().slice(2))}</li>);
        i++;
      }
      out.push(<ul key={k++} className="jd-ul">{items}</ul>);
      continue;
    }
    // Numbered list
    if (/^\d+[.)]\s/.test(line)) {
      const items = [];
      while (i < lines.length && /^\d+[.)]\s/.test(lines[i].trim())) {
        const content = lines[i].trim().replace(/^\d+[.)]\s+/, '');
        items.push(<li key={i}>{inlineMd(content)}</li>);
        i++;
      }
      out.push(<ol key={k++} className="jd-ol">{items}</ol>);
      continue;
    }
    // Blockquote (common in some JDs)
    if (line.startsWith('> ')) {
      out.push(<blockquote key={k++} className="jd-blockquote">{inlineMd(line.slice(2))}</blockquote>);
      i++; continue;
    }
    // Regular paragraph — collect consecutive body lines
    const paraLines = [];
    while (
      i < lines.length &&
      lines[i].trim() &&
      !lines[i].trim().startsWith('#') &&
      !/^[-*•+] /.test(lines[i].trim()) &&
      !/^\d+[.)]\s/.test(lines[i].trim()) &&
      !lines[i].trim().startsWith('> ') &&
      !/^[-*_]{3,}$/.test(lines[i].trim())
    ) {
      paraLines.push(lines[i].trim());
      i++;
    }
    if (paraLines.length) {
      out.push(<p key={k++} className="jd-p">{inlineMd(paraLines.join(' '))}</p>);
    }
  }
  return out;
}

/* ── helpers ── */
const STATUS_OPTIONS = ["", "new", "tiered", "tailored", "reviewed", "applied", "archived"];
const TIER_LABELS  = { 1: "Strongest match", 2: "Good match", 3: "Partial match", 4: "Weak match" };
const STATUS_STEPS = ["new", "tiered", "tailored", "reviewed", "applied"];

const ROLES = [
  "Senior Software Engineer",
  "Staff Engineer",
  "Platform Engineer",
  "Backend Engineer",
  "Site Reliability Engineer",
  "Engineering Manager",
  "Data Engineer",
  "ML Engineer",
];

/* ── Typewriter ── */
function Typewriter() {
  const [roleIdx, setRoleIdx] = useState(0);
  const [displayed, setDisplayed] = useState("");
  const [deleting, setDeleting] = useState(false);
  const [paused, setPaused] = useState(false);

  useEffect(() => {
    if (paused) {
      const t = setTimeout(() => { setDeleting(true); setPaused(false); }, 1600);
      return () => clearTimeout(t);
    }
    const target = ROLES[roleIdx];
    if (!deleting) {
      if (displayed.length < target.length) {
        const t = setTimeout(() => setDisplayed(target.slice(0, displayed.length + 1)), 55);
        return () => clearTimeout(t);
      } else {
        setPaused(true);
      }
    } else {
      if (displayed.length > 0) {
        const t = setTimeout(() => setDisplayed(displayed.slice(0, -1)), 28);
        return () => clearTimeout(t);
      } else {
        setDeleting(false);
        setRoleIdx(i => (i + 1) % ROLES.length);
      }
    }
  }, [displayed, deleting, paused, roleIdx]);

  return (
    <span className="typewriter">
      {displayed}<span className="typewriter-cursor">|</span>
    </span>
  );
}

/* ── HomeScreen ── */
function HomeScreen({ onAdd }) {
  const steps = [
    { icon: "📋", label: "Paste JD", desc: "Add any job description in seconds" },
    { icon: "🤖", label: "AI Scores", desc: "LLM tiers the match 1–4 against your resume" },
    { icon: "✨", label: "Tailor", desc: "Get a one-page ATS-ready resume, tailored to the role" },
  ];
  return (
    <div className="home">
      <div className="home-hero">
        <div className="home-logo-wrap">
          <div className="home-orbit">
            <div className="home-orbit-ring" />
            <div className="home-orbit-dot" />
          </div>
          <div className="home-logo-icon">🎯</div>
        </div>
        <h1 className="home-title">Jobs Agent</h1>
        <p className="home-sub">Your AI-powered job search copilot</p>
        <div className="home-typewriter-row">
          <span className="home-tw-label">Finding roles like</span>
          <Typewriter />
        </div>
        <button className="btn btn-primary home-cta" onClick={onAdd}>
          + Add your first job
        </button>
      </div>

      <div className="home-steps">
        {steps.map((s, i) => (
          <div className="home-step" key={i} style={{ animationDelay: `${i * 120}ms` }}>
            <div className="home-step-icon">{s.icon}</div>
            <div className="home-step-label">{s.label}</div>
            <div className="home-step-desc">{s.desc}</div>
            {i < steps.length - 1 && <div className="home-step-arrow">→</div>}
          </div>
        ))}
      </div>
    </div>
  );
}

function statusBadge(s) {
  return <span className={`badge badge-${s}`}>{s}</span>;
}
function tierBadge(t) {
  if (!t) return null;
  return <span className={`badge tier-badge-${t}`}>T{t}</span>;
}

/* ── Status pipeline stepper ── */
function StatusPipeline({ current, onSet, busy }) {
  const idx = STATUS_STEPS.indexOf(current);
  return (
    <div className="pipeline">
      {STATUS_STEPS.map((s, i) => {
        const done    = i < idx;
        const active  = i === idx;
        const future  = i > idx;
        const clickable = future && !["tiered","tailored"].includes(s);
        return (
          <div key={s} className="pipeline-item">
            <button
              className={`pipeline-step${done ? " done" : active ? " active" : ""}`}
              disabled={!clickable || busy}
              onClick={() => clickable && onSet(s)}
              title={clickable ? `Move to "${s}"` : s}
            >
              <span className="pipeline-dot">{done ? "✓" : i + 1}</span>
              <span className="pipeline-label">{s}</span>
            </button>
            {i < STATUS_STEPS.length - 1 && (
              <div className={`pipeline-line${done || active ? " lit" : ""}`} />
            )}
          </div>
        );
      })}
      <button
        className={`pipeline-step${current === "archived" ? " active" : ""}`}
        disabled={busy}
        onClick={() => onSet("archived")}
        title="Archive"
      >
        <span className="pipeline-dot">⊠</span>
        <span className="pipeline-label">archive</span>
      </button>
    </div>
  );
}

/* ── ResumeUploader ── */
function ResumeUploader() {
  const [resume, setResume] = useState(null);   // null = loading, false = none
  const [uploading, setUploading] = useState(false);
  const [drag, setDrag] = useState(false);
  const [msg, setMsg] = useState(null);         // { kind, text }
  const inputRef = useRef(null);

  useEffect(() => {
    fetchResume()
      .then(r => setResume(r.uploaded ? r : false))
      .catch(() => setResume(false));
  }, []);

  async function handleFile(file) {
    if (!file) return;
    if (!file.name.toLowerCase().endsWith(".pdf")) {
      setMsg({ kind: "err", text: "Please upload a PDF file." });
      return;
    }
    setUploading(true);
    setMsg(null);
    try {
      const result = await uploadResume(file);
      setResume(result);
      setMsg({ kind: "ok", text: `Uploaded "${result.filename}" — ${result.char_count.toLocaleString()} characters extracted.` });
    } catch (e) {
      setMsg({ kind: "err", text: String(e.message || e) });
    } finally {
      setUploading(false);
    }
  }

  function onDrop(e) {
    e.preventDefault();
    setDrag(false);
    const file = e.dataTransfer.files?.[0];
    handleFile(file);
  }

  return (
    <div className="resume-uploader">
      <div className="resume-uploader-hd">
        <div className="mcfg-title">Base Resume</div>
        {resume && (
          <div className="resume-status">
            <span className="resume-status-dot" />
            <span className="resume-status-name">{resume.filename}</span>
            <span className="resume-status-meta">{resume.char_count?.toLocaleString()} chars · {resume.uploaded_at ? new Date(resume.uploaded_at).toLocaleDateString() : ""}</span>
          </div>
        )}
      </div>

      <div
        className={`resume-dropzone${drag ? " drag" : ""}`}
        onDragOver={e => { e.preventDefault(); setDrag(true); }}
        onDragLeave={() => setDrag(false)}
        onDrop={onDrop}
        onClick={() => inputRef.current?.click()}
      >
        <input
          ref={inputRef}
          type="file"
          accept=".pdf"
          style={{ display: "none" }}
          onChange={e => handleFile(e.target.files?.[0])}
        />
        {uploading ? (
          <><Spinner /> <span>Extracting text…</span></>
        ) : (
          <>
            <span className="resume-dropzone-icon">📄</span>
            <span className="resume-dropzone-label">
              {resume ? "Drop a new PDF to replace" : "Drop your resume PDF here"}
            </span>
            <span className="resume-dropzone-sub">or click to browse · PDF only · max 10 MB</span>
          </>
        )}
      </div>

      {msg && <div className={`mcfg-msg mcfg-msg-${msg.kind}`}>{msg.text}</div>}

      {!resume && !uploading && (
        <p className="resume-fallback-note">
          No resume uploaded — using the default sample resume from <code>BASE_RESUME_PATH</code>.
        </p>
      )}
    </div>
  );
}

/* ── StatsPage ── */
const PROVIDER_MODELS = {
  openai:    ["gpt-4o-mini", "gpt-4o", "gpt-4-turbo", "gpt-3.5-turbo"],
  anthropic: ["claude-3-5-haiku-20241022", "claude-3-5-sonnet-20241022", "claude-opus-4-5", "claude-sonnet-4-5"],
  ollama:    ["gemma4:e2b", "gemma2:2b", "llama3.2", "mistral"],
};
const PROVIDER_LABELS = { openai: "OpenAI", anthropic: "Anthropic", ollama: "Local (Ollama)" };
const PROVIDER_ICONS  = { openai: "🤖", anthropic: "🧠", ollama: "🦙" };

function StatCard({ label, value, sub, color }) {
  return (
    <div className="stat-card">
      <div className="stat-label">{label}</div>
      <div className="stat-value" style={color ? { color } : {}}>{value}</div>
      {sub && <div className="stat-sub">{sub}</div>}
    </div>
  );
}

function BarChart({ days }) {
  const max = Math.max(...days.map(d => d.total_tokens), 1);
  return (
    <div className="bar-chart">
      {days.map((d, i) => (
        <div key={i} className="bar-col">
          <div className="bar-wrap">
            <div
              className="bar-fill"
              style={{ height: `${Math.max(Math.round((d.total_tokens / max) * 100), d.total_tokens > 0 ? 4 : 0)}%` }}
              title={`${d.date}: ${d.total_tokens.toLocaleString()} tokens (${d.calls} calls)`}
            />
          </div>
          <div className="bar-label">{d.date.slice(5)}</div>
        </div>
      ))}
    </div>
  );
}

function ModelConfigPanel({ onSaved }) {
  const [cfg, setCfg] = useState(null);
  const [form, setForm] = useState({ provider: "openai", api_key: "", base_url: "", model_name: "" });
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState(null);

  useEffect(() => {
    fetchModelConfig().then(c => {
      setCfg(c);
      setForm({ provider: c.provider, api_key: "", base_url: c.base_url || "", model_name: c.model_name });
    }).catch(() => {});
  }, []);

  async function onSave(e) {
    e.preventDefault();
    setSaving(true);
    setMsg(null);
    try {
      const body = {
        provider: form.provider,
        model_name: form.model_name || undefined,
        base_url: form.base_url || null,
      };
      if (form.api_key) body.api_key = form.api_key;
      const saved = await saveModelConfig(body);
      setCfg(saved);
      setForm(f => ({ ...f, api_key: "" }));
      setMsg({ kind: "ok", text: "Config saved — new LLM calls will use this model." });
      onSaved?.();
    } catch (e) {
      setMsg({ kind: "err", text: String(e.message || e) });
    } finally {
      setSaving(false);
    }
  }

  function onProviderChange(p) {
    setForm(f => ({ ...f, provider: p, model_name: PROVIDER_MODELS[p]?.[0] || "", base_url: p === "ollama" ? "http://127.0.0.1:11434/v1" : "" }));
  }

  return (
    <div className="mcfg-card">
      <div className="mcfg-header">
        <div className="mcfg-title">Model Configuration</div>
        {cfg && (
          <div className="mcfg-active">
            Active: <span className="mcfg-active-val">{PROVIDER_ICONS[cfg.provider]} {cfg.model_name}</span>
            {cfg.source === "env" && <span className="mcfg-src">(from .env)</span>}
            {cfg.api_key_set && <span className="mcfg-key-set">🔑 key set</span>}
          </div>
        )}
      </div>

      <form className="mcfg-form" onSubmit={onSave}>
        <div className="mcfg-providers">
          {Object.entries(PROVIDER_LABELS).map(([p, label]) => (
            <button
              key={p} type="button"
              className={`mcfg-provider-btn${form.provider === p ? " active" : ""}`}
              onClick={() => onProviderChange(p)}
            >
              {PROVIDER_ICONS[p]} {label}
            </button>
          ))}
        </div>

        <div className="mcfg-fields">
          <div className="field">
            <div className="field-label">
              {form.provider === "ollama" ? "Model name" : "API Key"}
              {form.provider !== "ollama" && cfg?.api_key_set && <span className="mcfg-set-hint"> (leave blank to keep current)</span>}
            </div>
            {form.provider === "ollama" ? (
              <input
                placeholder="gemma4:e2b"
                value={form.model_name}
                onChange={e => setForm(f => ({ ...f, model_name: e.target.value }))}
              />
            ) : (
              <input
                type="password"
                placeholder={cfg?.api_key_set ? "••••••••••••  (set — leave blank to keep)" : `${PROVIDER_LABELS[form.provider]} API key`}
                value={form.api_key}
                onChange={e => setForm(f => ({ ...f, api_key: e.target.value }))}
              />
            )}
          </div>

          {form.provider !== "ollama" && (
            <div className="field">
              <div className="field-label">Model</div>
              <select
                className="filter-sel" style={{ flex: "unset" }}
                value={form.model_name}
                onChange={e => setForm(f => ({ ...f, model_name: e.target.value }))}
              >
                {PROVIDER_MODELS[form.provider].map(m => <option key={m} value={m}>{m}</option>)}
                <option value={form.model_name}>{form.model_name}</option>
              </select>
            </div>
          )}

          {form.provider === "ollama" && (
            <div className="field">
              <div className="field-label">Base URL</div>
              <input
                placeholder="http://127.0.0.1:11434/v1"
                value={form.base_url}
                onChange={e => setForm(f => ({ ...f, base_url: e.target.value }))}
              />
            </div>
          )}
        </div>

        {msg && <div className={`mcfg-msg mcfg-msg-${msg.kind}`}>{msg.text}</div>}

        <button type="submit" className="btn btn-primary btn-sm" disabled={saving} style={{ alignSelf: "flex-end" }}>
          {saving ? <><Spinner /> Saving…</> : "Save config"}
        </button>
      </form>
    </div>
  );
}

function StatsPage() {
  const [stats, setStats] = useState(null);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState(null);

  const load = useCallback(() => {
    setLoading(true);
    fetchStats()
      .then(setStats)
      .catch(e => setErr(String(e.message || e)))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => { load(); }, [load]);

  if (loading) return <div className="stats-loading"><Spinner /> Loading usage…</div>;
  if (err) return <div className="stats-err">{err}</div>;

  const fmt = n => n == null ? "—" : n >= 1000 ? `${(n / 1000).toFixed(1)}k` : String(n);

  return (
    <div className="stats-page">
      <div className="stats-hero">
        <div className="stats-hero-icon">📊</div>
        <h2 className="stats-hero-title">Dashboard</h2>
        <p className="stats-hero-sub">Token usage &amp; model configuration</p>
      </div>

      <ResumeUploader />

      <ModelConfigPanel />

      {stats && <>
        <div className="stat-grid">
          <StatCard label="Total tokens (all time)" value={fmt(stats.total.total_tokens)} sub={`${stats.total.calls} calls`} color="#a5b4fc" />
          <StatCard label="Tokens today"            value={fmt(stats.today.total_tokens)} sub={`${stats.today.calls} calls`} color="#86efac" />
          <StatCard label="Prompt tokens (total)"   value={fmt(stats.total.prompt_tokens)} sub="input" />
          <StatCard label="Completion tokens"       value={fmt(stats.total.completion_tokens)} sub="output" />
        </div>

        <div className="stats-section">
          <div className="stats-section-title">Last 14 days</div>
          <BarChart days={stats.by_day} />
        </div>

        {Object.keys(stats.by_model).length > 0 && (
          <div className="stats-section">
            <div className="stats-section-title">By model</div>
            <div className="op-grid">
              {Object.entries(stats.by_model).map(([model, s]) => (
                <div key={model} className="op-card">
                  <div className="op-icon">🤖</div>
                  <div className="op-name" style={{ wordBreak: "break-all" }}>{model}</div>
                  <div className="op-tokens">{fmt(s.total_tokens)} tokens</div>
                  <div className="op-calls">{s.calls} calls · {fmt(s.prompt_tokens)} in · {fmt(s.completion_tokens)} out</div>
                </div>
              ))}
            </div>
          </div>
        )}

        {Object.keys(stats.by_operation).length > 0 && (
          <div className="stats-section">
            <div className="stats-section-title">By operation</div>
            <div className="op-grid">
              {Object.entries(stats.by_operation).map(([op, s]) => (
                <div key={op} className="op-card">
                  <div className="op-icon">{op === "score" ? "🎯" : "✨"}</div>
                  <div className="op-name">{op === "score" ? "Tier scoring" : "Resume tailoring"}</div>
                  <div className="op-tokens">{fmt(s.total_tokens)} tokens</div>
                  <div className="op-calls">{s.calls} calls · {fmt(s.prompt_tokens)} in · {fmt(s.completion_tokens)} out</div>
                </div>
              ))}
            </div>
          </div>
        )}
      </>}
    </div>
  );
}

/* ── Refinement modal ── */
const MODAL_META = {
  score: {
    title: "Re-score this job",
    desc: <>You already have a score for this job. Tell the LLM <strong>what to focus on differently</strong> — it will be added to the prompt alongside the job description and resume.</>,
    placeholder: "e.g. Emphasise my distributed systems experience more; the current score may be underweighting my Kafka and gRPC work relative to the JD requirements.",
    confirmLabel: "⚡ Re-score",
  },
  tailor: {
    title: "Re-tailor the resume",
    desc: <>You already have a tailored resume. Describe <strong>what changes you want</strong> in this revision — the LLM will follow these instructions on top of the usual tailoring rules.</>,
    placeholder: "e.g. Lead with the platform engineering angle, cut the frontend mentions entirely, and add more quantified latency/throughput metrics from my last role.",
    confirmLabel: "✦ Re-tailor",
  },
};

function RefinementModal({ type, onConfirm, onCancel }) {
  const [note, setNote] = useState("");
  const meta = MODAL_META[type];

  function handleKey(e) {
    if (e.key === "Escape") onCancel();
    if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) onConfirm(note.trim() || null);
  }

  return (
    <div className="modal-overlay" onMouseDown={e => e.target === e.currentTarget && onCancel()}>
      <div className="modal" onKeyDown={handleKey}>
        <div className="modal-header">
          <div className="modal-title">{meta.title}</div>
          <button className="modal-close" onClick={onCancel} aria-label="Close">✕</button>
        </div>
        <div className="modal-body">
          <p className="modal-desc">{meta.desc}</p>
          <div className="field">
            <div className="field-label">Additional instructions <span style={{ fontWeight: 400, color: "var(--muted)" }}>(optional — leave blank to re-run with the same prompt)</span></div>
            <textarea
              className="modal-textarea"
              autoFocus
              rows={4}
              placeholder={meta.placeholder}
              value={note}
              onChange={e => setNote(e.target.value)}
            />
          </div>
        </div>
        <div className="modal-footer">
          <button className="btn btn-secondary" onClick={onCancel}>Cancel</button>
          <button className="btn btn-primary" onClick={() => onConfirm(note.trim() || null)}>
            {meta.confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
}

/* ── Toast ── */
function Toast({ msg, kind, onDone }) {
  useEffect(() => {
    const id = setTimeout(onDone, 3800);
    return () => clearTimeout(id);
  }, [onDone]);
  return <div className={`toast toast-${kind}`}>{msg}</div>;
}

/* ── Spinner ── */
function Spinner() { return <span className="spinner" />; }

/* ── Sidebar skeleton ── */
function SkelCard() {
  return (
    <div className="skel-card">
      <div className="skeleton skel-line w60" />
      <div className="skeleton skel-line w40" />
    </div>
  );
}

export default function App() {
  const [page, setPage] = useState("jobs"); // "jobs" | "stats"
  // lgtm[js/clear-text-storage-of-sensitive-data] — personal local-only tool; token never leaves the user's own machine
  const [apiToken, setApiToken] = useState(() => localStorage.getItem("jobs_agent_api_token") || ""); // lgtm[js/clear-text-storage-of-sensitive-data]
  const [statusFilter, setStatusFilter] = useState("");
  const [tierFilter, setTierFilter] = useState("");
  const [list, setList] = useState({ items: [], total: 0 });
  const [loading, setLoading] = useState(false);
  const [selectedId, setSelectedId] = useState(null);
  const [detail, setDetail] = useState(null);
  // { jobId, type } | null  — tracks which job+action is in flight
  const [action, setAction] = useState(null);
  const [modal, setModal] = useState(null); // { type, resolve } | null
  const [toast, setToast] = useState(null); // { msg, kind }
  const [showAddForm, setShowAddForm] = useState(false);
  const [form, setForm] = useState({ company: "", title: "", jd_text: "", source_url: "", location: "" });

  const toastId = useRef(0);
  const mainBodyRef = useRef(null);

  const notify = useCallback((msg, kind = "err") => {
    toastId.current += 1;
    setToast({ msg, kind, id: toastId.current });
  }, []);

  const saveToken = useCallback(() => {
    localStorage.setItem("jobs_agent_api_token", apiToken.trim()); // lgtm[js/clear-text-storage-of-sensitive-data]
    notify("Token saved", "ok");
  }, [apiToken, notify]);

  const loadList = useCallback(async () => {
    setLoading(true);
    try {
      const data = await fetchJobs({
        status: statusFilter || undefined,
        tier: tierFilter ? Number(tierFilter) : undefined,
      });
      setList(data);
    } catch (e) {
      notify(String(e.message || e));
    } finally {
      setLoading(false);
    }
  }, [statusFilter, tierFilter, notify]);

  useEffect(() => { loadList(); }, [loadList]);

  const loadDetail = useCallback(async (id) => {
    if (!id) { setDetail(null); return; }
    try {
      setDetail(await fetchJob(id));
    } catch (e) {
      notify(String(e.message || e));
    }
  }, [notify]);

  useEffect(() => {
    loadDetail(selectedId);
    if (mainBodyRef.current) mainBodyRef.current.scrollTop = 0;
  }, [selectedId, loadDetail]);

  async function run(jobId, type, fn) {
    setAction({ jobId, type });
    try { return await fn(); }
    catch (e) { notify(String(e.message || e)); }
    finally { setAction(null); }
  }

  // helpers: is THIS job+action running?
  function isRunning(jobId, type) { return action?.jobId === jobId && action?.type === type; }
  function isBusy(jobId) { return action?.jobId === jobId; }

  async function onCreateJob(e) {
    e.preventDefault();
    await run(null, "create", async () => {
      await createJob({ ...form, source_url: form.source_url || null, location: form.location || null });
      setForm({ company: "", title: "", jd_text: "", source_url: "", location: "" });
      setShowAddForm(false);
      notify("Job added", "ok");
      await loadList();
    });
  }

  // Promise-based refinement prompt: resolves with note string | null, or false if cancelled
  function askForNote(type) {
    return new Promise(resolve => setModal({ type, resolve }));
  }
  function onModalConfirm(note) { const r = modal.resolve; setModal(null); r(note); }
  function onModalCancel()      { const r = modal.resolve; setModal(null); r(false); }

  async function onScore() {
    if (!selectedId) return;
    let note = null;
    if (detail?.latest_score) {
      const result = await askForNote("score");
      if (result === false) return; // user cancelled
      note = result;
    }
    await run(selectedId, "score", async () => {
      const j = await scoreJob(selectedId, note);
      setDetail(j);
      await loadList();
      notify("Scoring complete", "ok");
    });
  }

  async function onTailor() {
    if (!selectedId) return;
    let note = null;
    if (detail?.latest_tailored) {
      const result = await askForNote("tailor");
      if (result === false) return; // user cancelled
      note = result;
    }
    await run(selectedId, "tailor", async () => {
      const j = await tailorJob(selectedId, note);
      setDetail(j);
      await loadList();
      notify("Resume tailored", "ok");
    });
  }

  async function onDownload() {
    if (!selectedId) return;
    await run(selectedId, "download", async () => {
      await downloadTailoredMarkdown(selectedId);
    });
  }

  async function onDownloadPdf() {
    if (!selectedId) return;
    await run(selectedId, "download-pdf", async () => {
      await downloadTailoredPdf(selectedId);
    });
  }

  async function onDownloadDocx() {
    if (!selectedId) return;
    await run(selectedId, "download-docx", async () => {
      await downloadTailoredDocx(selectedId);
    });
  }

  async function onSetStatus(next) {
    if (!selectedId) return;
    await run(selectedId, `status:${next}`, async () => {
      const j = await patchJob(selectedId, { status: next });
      setDetail(j);
      await loadList();
    });
  }

  const tierOpts = useMemo(() => ["", "1", "2", "3", "4"], []);

  return (
    <div className="app">
      {/* TOPBAR */}
      <header className="topbar">
        <div className="topbar-logo">
          <div className="topbar-logo-dot" />
          Jobs Agent
        </div>
        <nav className="topbar-nav">
          <button className={`nav-tab${page === "jobs" ? " active" : ""}`} onClick={() => setPage("jobs")}>
            📋 Jobs
          </button>
          <button className={`nav-tab${page === "stats" ? " active" : ""}`} onClick={() => setPage("stats")}>
            📊 Dashboard
          </button>
        </nav>
        <div className="topbar-sep" />
        <div className="token-form">
          <input
            className="token-input"
            type="password"
            placeholder="API token (optional)"
            value={apiToken}
            onChange={e => setApiToken(e.target.value)}
            onKeyDown={e => e.key === "Enter" && saveToken()}
          />
          <button className="btn btn-secondary btn-sm" onClick={saveToken}>Save</button>
        </div>
      </header>

      {page === "stats" && <div className="main-body stats-scroll"><StatsPage /></div>}

      <div className="workspace" style={{ display: page === "jobs" ? "flex" : "none" }}>
        {/* SIDEBAR */}
        <aside className="sidebar">
          <div className="sidebar-hd">
            <div className="sidebar-hd-row">
              <span className="sidebar-label">Jobs</span>
              <div style={{ display: "flex", gap: 6 }}>
                <span className="count-pill">{list.total}</span>
                <button className="btn btn-ghost btn-sm" onClick={loadList} disabled={loading} title="Refresh">
                  {loading ? <Spinner /> : "↺"}
                </button>
                <button className="btn btn-primary btn-sm" onClick={() => setShowAddForm(v => !v)}>
                  {showAddForm ? "✕" : "+ Add"}
                </button>
              </div>
            </div>
            <div className="filters">
              <select className="filter-sel" value={statusFilter} onChange={e => setStatusFilter(e.target.value)}>
                {STATUS_OPTIONS.map(s => <option key={s || "all"} value={s}>{s || "All statuses"}</option>)}
              </select>
              <select className="filter-sel" value={tierFilter} onChange={e => setTierFilter(e.target.value)}>
                {tierOpts.map(t => <option key={t || "all"} value={t}>{t ? `Tier ${t}` : "All tiers"}</option>)}
              </select>
            </div>
          </div>

          <div className="job-list">
            {loading
              ? [1,2,3].map(i => <SkelCard key={i} />)
              : list.items.length === 0
                ? <div className="empty"><div className="empty-icon">📋</div>No jobs yet</div>
                : list.items.map(j => (
                  <div
                    key={j.id}
                    className={`job-card${j.id === selectedId ? " active" : ""}${j.latest_score ? ` job-tier-${j.latest_score.tier}` : ""}`}
                    onClick={() => setSelectedId(j.id)}
                  >
                    <div className="job-card-top">
                      <div className="job-card-title">{j.title}</div>
                      <div className="job-card-badges">
                        {isBusy(j.id) && <Spinner />}
                        {j.latest_score && tierBadge(j.latest_score.tier)}
                        {statusBadge(j.status)}
                      </div>
                    </div>
                    <div className="job-card-company">{j.company}{j.location ? ` · ${j.location}` : ""}</div>
                  </div>
                ))
            }
          </div>
        </aside>

        {/* MAIN */}
        <main className="main">
          <div className="main-body" ref={mainBodyRef}>
            {/* ADD FORM */}
            {showAddForm && (
              <div className="card">
                <div className="card-label">Add job</div>
                <form className="add-form" onSubmit={onCreateJob}>
                  <div className="field">
                    <div className="field-label">Company *</div>
                    <input required placeholder="Acme Corp" value={form.company}
                      onChange={e => setForm(f => ({ ...f, company: e.target.value }))} />
                  </div>
                  <div className="field">
                    <div className="field-label">Title *</div>
                    <input required placeholder="Senior Software Engineer" value={form.title}
                      onChange={e => setForm(f => ({ ...f, title: e.target.value }))} />
                  </div>
                  <div className="field">
                    <div className="field-label">Location</div>
                    <input placeholder="Remote / New York" value={form.location}
                      onChange={e => setForm(f => ({ ...f, location: e.target.value }))} />
                  </div>
                  <div className="field">
                    <div className="field-label">Source URL</div>
                    <input placeholder="https://…" value={form.source_url}
                      onChange={e => setForm(f => ({ ...f, source_url: e.target.value }))} />
                  </div>
                  <div className="field full">
                    <div className="field-label">Job description *</div>
                    <textarea required rows={7} placeholder="Paste the full job description…" value={form.jd_text}
                      onChange={e => setForm(f => ({ ...f, jd_text: e.target.value }))} />
                  </div>
                  <div className="full" style={{ display: "flex", gap: 8, justifyContent: "flex-end" }}>
                    <button type="button" className="btn btn-secondary" onClick={() => setShowAddForm(false)}>Cancel</button>
                    <button type="submit" className="btn btn-primary" disabled={isRunning(null, "create")}>
                      {isRunning(null, "create") ? <><Spinner /> Creating…</> : "Create job"}
                    </button>
                  </div>
                </form>
              </div>
            )}

            {/* DETAIL */}
            {detail ? (
              <>
                {/* ── Header card ── */}
                <div className={`detail-card detail-tier-${detail.latest_score?.tier || 0}`}>
                  <div className="detail-accent" />
                  <div className="detail-header-inner">
                    <div className="detail-header-text">
                      <div className="detail-company">{detail.company}{detail.location ? ` · ${detail.location}` : ""}</div>
                      <div className="detail-title">{detail.title}</div>
                    </div>
                    {detail.latest_score && (
                      <div className={`tier-ring tier-ring-${detail.latest_score.tier}`}>
                        <span className="tier-ring-num">{detail.latest_score.tier}</span>
                        <span className="tier-ring-label">tier</span>
                      </div>
                    )}
                  </div>

                  <div className="detail-actions">
                    <button className="action-btn action-btn-primary" disabled={isBusy(detail.id)} onClick={onScore}>
                      {isRunning(detail.id, "score")
                        ? <><Spinner /><span>Scoring…</span></>
                        : <><span className="action-btn-icon">⚡</span><span>Run tier</span></>}
                    </button>
                    <button className="action-btn action-btn-secondary" disabled={isBusy(detail.id)} onClick={onTailor}>
                      {isRunning(detail.id, "tailor")
                        ? <><Spinner /><span>Tailoring…</span></>
                        : <><span className="action-btn-icon">✦</span><span>Tailor resume</span></>}
                    </button>
                    {detail.latest_tailored && (<>
                      <button className="action-btn action-btn-ghost" disabled={isBusy(detail.id)} onClick={onDownloadPdf}>
                        {isRunning(detail.id, "download-pdf")
                          ? <><Spinner /><span>Generating…</span></>
                          : <><span className="action-btn-icon">⬇</span><span>PDF</span></>}
                      </button>
                      <button className="action-btn action-btn-ghost" disabled={isBusy(detail.id)} onClick={onDownloadDocx}>
                        {isRunning(detail.id, "download-docx")
                          ? <><Spinner /><span>Generating…</span></>
                          : <><span className="action-btn-icon">⬇</span><span>Word</span></>}
                      </button>
                      <button className="action-btn action-btn-ghost" disabled={isBusy(detail.id)} onClick={onDownload}>
                        {isRunning(detail.id, "download")
                          ? <><Spinner /><span>Downloading…</span></>
                          : <><span className="action-btn-icon">↓</span><span>.md</span></>}
                      </button>
                    </>)}
                  </div>

                  <StatusPipeline current={detail.status} busy={isBusy(detail.id)} onSet={onSetStatus} />
                </div>

                {/* ── Score card ── */}
                {detail.latest_score && (
                  <div className={`score-card score-card-${detail.latest_score.tier}`}>
                    <div className="score-card-header">
                      <div className="score-card-label">AI Match Analysis</div>
                      <div className="score-model-tag">{detail.latest_score.model_id || "unknown model"}</div>
                    </div>
                    <div className="score-match-label">{TIER_LABELS[detail.latest_score.tier]}</div>
                    <p className="score-rationale">{detail.latest_score.score_json.rationale}</p>

                    {detail.latest_score.score_json.signals?.length > 0 && (
                      <div className="chips-section">
                        <div className="chips-hd chips-hd-sig">✓ Signals</div>
                        <div className="chips">
                          {detail.latest_score.score_json.signals.map((s, i) => (
                            <span key={i} className="chip chip-sig">{s}</span>
                          ))}
                        </div>
                      </div>
                    )}
                    {detail.latest_score.score_json.gaps?.length > 0 && (
                      <div className="chips-section">
                        <div className="chips-hd chips-hd-gap">✗ Gaps</div>
                        <div className="chips">
                          {detail.latest_score.score_json.gaps.map((g, i) => (
                            <span key={i} className="chip chip-gap">{g}</span>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>
                )}

                <details className="jd-toggle" open>
                  <summary>Job description</summary>
                  <div className="jd-body">{renderJD(detail.jd_text)}</div>
                </details>
              </>
            ) : !showAddForm && list.total === 0 && !loading ? (
              <HomeScreen onAdd={() => setShowAddForm(true)} />
            ) : !showAddForm && (
              <div className="welcome">
                <div className="welcome-icon">🎯</div>
                <h2>Select a job</h2>
                <p>Pick a job from the sidebar or add a new one to get started.</p>
              </div>
            )}
          </div>
        </main>
      </div>

      {modal && (
        <RefinementModal type={modal.type} onConfirm={onModalConfirm} onCancel={onModalCancel} />
      )}

      {toast && (
        <Toast key={toast.id} msg={toast.msg} kind={toast.kind} onDone={() => setToast(null)} />
      )}
    </div>
  );
}
