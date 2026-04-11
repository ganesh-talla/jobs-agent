import { useCallback, useEffect, useMemo, useState } from "react";
import {
  createJob,
  downloadTailoredMarkdown,
  fetchJob,
  fetchJobs,
  patchJob,
  scoreJob,
  tailorJob,
} from "./api.js";

const STATUS_OPTIONS = ["", "new", "tiered", "tailored", "reviewed", "applied", "archived"];

export default function App() {
  const [apiToken, setApiToken] = useState(() => window.localStorage.getItem("jobs_agent_api_token") || "");
  const [statusFilter, setStatusFilter] = useState("");
  const [tierFilter, setTierFilter] = useState("");
  const [list, setList] = useState({ items: [], total: 0 });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [selectedId, setSelectedId] = useState(null);
  const [detail, setDetail] = useState(null);
  const [busy, setBusy] = useState(false);
  const [form, setForm] = useState({
    company: "",
    title: "",
    jd_text: "",
    source_url: "",
    location: "",
  });

  const saveToken = useCallback(() => {
    window.localStorage.setItem("jobs_agent_api_token", apiToken.trim());
  }, [apiToken]);

  const loadList = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchJobs({
        status: statusFilter || undefined,
        tier: tierFilter ? Number(tierFilter) : undefined,
      });
      setList(data);
    } catch (e) {
      setError(String(e.message || e));
    } finally {
      setLoading(false);
    }
  }, [statusFilter, tierFilter]);

  useEffect(() => {
    loadList();
  }, [loadList]);

  const loadDetail = useCallback(async (id) => {
    if (!id) {
      setDetail(null);
      return;
    }
    setError(null);
    try {
      const j = await fetchJob(id);
      setDetail(j);
    } catch (e) {
      setError(String(e.message || e));
    }
  }, []);

  useEffect(() => {
    loadDetail(selectedId);
  }, [selectedId, loadDetail]);

  const tierOpts = useMemo(() => ["", "1", "2", "3", "4"], []);

  async function onCreateJob(e) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await createJob({
        company: form.company,
        title: form.title,
        jd_text: form.jd_text,
        source_url: form.source_url || null,
        location: form.location || null,
      });
      setForm({ company: "", title: "", jd_text: "", source_url: "", location: "" });
      await loadList();
    } catch (err) {
      setError(String(err.message || err));
    } finally {
      setBusy(false);
    }
  }

  async function onScore() {
    if (!selectedId) return;
    setBusy(true);
    setError(null);
    try {
      const j = await scoreJob(selectedId);
      setDetail(j);
      await loadList();
    } catch (err) {
      setError(String(err.message || err));
    } finally {
      setBusy(false);
    }
  }

  async function onTailor() {
    if (!selectedId) return;
    setBusy(true);
    setError(null);
    try {
      const j = await tailorJob(selectedId);
      setDetail(j);
      await loadList();
    } catch (err) {
      setError(String(err.message || err));
    } finally {
      setBusy(false);
    }
  }

  async function onDownloadTailored() {
    if (!selectedId) return;
    setBusy(true);
    setError(null);
    try {
      await downloadTailoredMarkdown(selectedId);
    } catch (err) {
      setError(String(err.message || err));
    } finally {
      setBusy(false);
    }
  }

  async function onSetStatus(next) {
    if (!selectedId) return;
    setBusy(true);
    setError(null);
    try {
      const j = await patchJob(selectedId, { status: next });
      setDetail(j);
      await loadList();
    } catch (err) {
      setError(String(err.message || err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="layout">
      <header className="header">
        <h1>Jobs Agent</h1>
        <p className="muted">Local POC — software roles, cloud LLM tiering and tailored resumes.</p>
      </header>

      <section className="panel">
        <h2>API access</h2>
        <p className="muted small">
          If the backend has <code>API_TOKEN</code> set, paste the same value here (stored in this browser only).
        </p>
        <div className="row">
          <input
            className="grow"
            type="password"
            placeholder="Optional API token"
            value={apiToken}
            onChange={(e) => setApiToken(e.target.value)}
          />
          <button type="button" onClick={saveToken}>
            Save token
          </button>
        </div>
      </section>

      <div className="grid">
        <section className="panel">
          <div className="row spread">
            <h2>Jobs</h2>
            <button type="button" onClick={loadList} disabled={loading}>
              Refresh
            </button>
          </div>
          <div className="row filters">
            <label>
              Status
              <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
                {STATUS_OPTIONS.map((s) => (
                  <option key={s || "all"} value={s}>
                    {s || "all"}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Tier
              <select value={tierFilter} onChange={(e) => setTierFilter(e.target.value)}>
                {tierOpts.map((t) => (
                  <option key={t || "all"} value={t}>
                    {t || "all"}
                  </option>
                ))}
              </select>
            </label>
          </div>
          {error && <div className="error">{error}</div>}
          {loading ? (
            <p className="muted">Loading…</p>
          ) : (
            <table className="table">
              <thead>
                <tr>
                  <th>ID</th>
                  <th>Company</th>
                  <th>Title</th>
                  <th>Status</th>
                  <th>Tier</th>
                </tr>
              </thead>
              <tbody>
                {list.items.map((j) => (
                  <tr
                    key={j.id}
                    className={j.id === selectedId ? "selected" : ""}
                    onClick={() => setSelectedId(j.id)}
                  >
                    <td>{j.id}</td>
                    <td>{j.company}</td>
                    <td>{j.title}</td>
                    <td>{j.status}</td>
                    <td>{j.latest_score ? j.latest_score.tier : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          <p className="muted small">Total: {list.total}</p>
        </section>

        <section className="panel">
          <h2>Add job</h2>
          <form className="form" onSubmit={onCreateJob}>
            <label>
              Company
              <input
                required
                value={form.company}
                onChange={(e) => setForm((f) => ({ ...f, company: e.target.value }))}
              />
            </label>
            <label>
              Title
              <input
                required
                value={form.title}
                onChange={(e) => setForm((f) => ({ ...f, title: e.target.value }))}
              />
            </label>
            <label>
              Location (optional)
              <input value={form.location} onChange={(e) => setForm((f) => ({ ...f, location: e.target.value }))} />
            </label>
            <label>
              Source URL (optional)
              <input value={form.source_url} onChange={(e) => setForm((f) => ({ ...f, source_url: e.target.value }))} />
            </label>
            <label>
              Job description
              <textarea
                required
                rows={8}
                value={form.jd_text}
                onChange={(e) => setForm((f) => ({ ...f, jd_text: e.target.value }))}
              />
            </label>
            <button type="submit" disabled={busy}>
              Create job
            </button>
          </form>
        </section>
      </div>

      {detail && (
        <section className="panel detail">
          <div className="row spread">
            <h2>
              Job {detail.id}: {detail.title}
            </h2>
            <span className="pill">{detail.status}</span>
          </div>
          <p className="muted">
            {detail.company}
            {detail.location ? ` · ${detail.location}` : ""}
          </p>
          <div className="row actions">
            <button type="button" disabled={busy} onClick={onScore}>
              Run tier (LLM)
            </button>
            <button type="button" disabled={busy} onClick={onTailor}>
              Tailor resume (LLM)
            </button>
            {detail.latest_tailored && (
              <button type="button" className="secondary" disabled={busy} onClick={onDownloadTailored}>
                Download tailored .md
              </button>
            )}
          </div>
          <div className="row actions">
            <span className="muted small">Set status:</span>
            {["reviewed", "applied", "archived"].map((s) => (
              <button key={s} type="button" disabled={busy} onClick={() => onSetStatus(s)}>
                {s}
              </button>
            ))}
          </div>
          {detail.latest_score && (
            <div className="score-block">
              <h3>
                Tier {detail.latest_score.tier}{" "}
                <span className="muted small">(model {detail.latest_score.model_id || "n/a"})</span>
              </h3>
              <p>{detail.latest_score.score_json.rationale}</p>
              {detail.latest_score.score_json.gaps?.length > 0 && (
                <>
                  <h4>Gaps</h4>
                  <ul>
                    {detail.latest_score.score_json.gaps.map((g, i) => (
                      <li key={i}>{g}</li>
                    ))}
                  </ul>
                </>
              )}
            </div>
          )}
          <details>
            <summary>Full job description</summary>
            <pre className="jd">{detail.jd_text}</pre>
          </details>
        </section>
      )}
    </div>
  );
}
