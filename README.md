# Jobs Agent (local POC)

Phased proof-of-concept for **software-engineering** roles: ingest job descriptions, **tier** them (1–4) against a **base resume** using a **cloud LLM**, then **tailor** a one-page **ATS-friendly** Markdown resume per job. Data lives in **SQLite** plus files under `data/tailored/`.

This repository does **not** implement LinkedIn scraping. Use the checked-in **JD fixtures** under [`data/samples/jds/`](data/samples/jds/README.md) or paste your own descriptions.

## Prerequisites

- **Python 3.9+** (tested with 3.9)
- **Node.js 20+** and **npm** (for the React UI)
- **OpenAI API key** for tiering and tailoring (`OPENAI_API_KEY`)

## Quick start

### 1. Backend

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
# Edit .env: set OPENAI_API_KEY, optionally API_TOKEN and BASE_RESUME_PATH
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

On startup the app runs **`alembic upgrade head`** (SQLite database at `data/app.db` relative to the **repository root**).

### 2. Frontend

From a **second** terminal:

```bash
cd frontend
npm install
npm run dev
```

Open `http://127.0.0.1:5173`. The Vite dev server **proxies** `/api` and `/health` to `http://127.0.0.1:8000`.

If you set `API_TOKEN` in the backend `.env`, paste the same token in the UI (“Save token”) so requests send `Authorization: Bearer …`.

### 3. Base resume and fixtures

- Base resumes: [`data/samples/`](data/samples/README.md) — default `BASE_RESUME_PATH=data/samples/base_resume_8y.md`.
- Synthetic JDs: [`data/samples/jds/`](data/samples/jds/README.md).

## API (summary)

| Method | Path | Description |
| --- | --- | --- |
| `POST` | `/api/jobs` | Create job (`company`, `title`, `jd_text`, optional `source_url`, `location`) |
| `POST` | `/api/jobs/bulk` | Bulk create `{ "jobs": [ ... ] }` |
| `GET` | `/api/jobs` | List jobs; query `status`, `tier` (latest score) |
| `GET` | `/api/jobs/{id}` | Job detail with latest score and tailored artifact metadata |
| `PATCH` | `/api/jobs/{id}` | Update `status` and/or application `notes` |
| `POST` | `/api/jobs/{id}/score` | Cloud LLM tier + rationale (requires `OPENAI_API_KEY`) |
| `POST` | `/api/jobs/{id}/tailor` | Cloud LLM one-page Markdown; writes `data/tailored/…` |
| `GET` | `/api/jobs/{id}/tailored-download` | Download tailored Markdown file |

## Security notes (local POC)

- **Never** expose `OPENAI_API_KEY` to the browser; it stays in backend `.env` only.
- Optional shared **`API_TOKEN`** gates all `/api/*` routes (and download) with `Authorization: Bearer`.
- Tailored files are written only under **`data/tailored/`** with paths validated against the repo root.

## ATS-friendly Markdown

Authoring rules for base and tailored resumes are described in [`data/samples/README.md`](data/samples/README.md) (single-column structure, `##` section order, plain contact lines, ASCII bullets).

## Git workflow (per phase / PRs)

If you want **one PR per phase** for self-review, a workable GitHub flow is:

1. `git init` and create an empty **`main`** branch with a short README commit (already satisfied if you clone with history).
2. For each phase, create a branch (e.g. `phase/0-samples`, `phase/1-backend`, …), commit only that phase’s changes, push, and open a PR into `main`.
3. After you merge each PR on GitHub, pull **`main`** locally before starting the next phase branch.

This repo may ship as a **single** initial commit in your environment; you can still split history with interactive rebase or by re-applying patches if you need separate PRs retroactively.

## Layout

- `backend/` — FastAPI, SQLAlchemy, Alembic, OpenAI integration
- `frontend/` — React + Vite UI
- `data/samples/` — tracked sample resumes and JD fixtures
- `data/tailored/` — **gitignored** tailored Markdown output
- `data/app.db` — **gitignored** SQLite database
