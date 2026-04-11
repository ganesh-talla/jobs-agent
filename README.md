# Jobs Agent (local POC)

Phased proof-of-concept for **software-engineering** roles: ingest job descriptions, **tier** them (1–4) against a **base resume** using a **cloud LLM**, then **tailor** a one-page **ATS-friendly** Markdown resume per job. Data lives in **SQLite** plus files under `data/tailored/`.

This repository does **not** implement LinkedIn scraping. Use the checked-in **JD fixtures** under [`data/samples/jds/`](data/samples/jds/README.md) or paste your own descriptions.

## Prerequisites

- **Python 3.9+** (tested with 3.9)
- **Node.js 20+** and **npm** (for the React UI)
- **OpenAI API key** for tiering and tailoring (`OPENAI_API_KEY`), **or** a local **OpenAI-compatible** server (see below).

## Local LLM (Gemma, Ollama, LM Studio, vLLM)

The backend uses the **OpenAI Python SDK** with an optional **`OPENAI_BASE_URL`**, so any server that implements **`/v1/chat/completions`** the same way can work.

1. Run your local stack (examples):
   - **Ollama:** `ollama serve` then `ollama pull gemma2` (or another Gemma-tagged model; use the exact name `ollama list` shows).
   - **LM Studio:** start the local server (often port **1234**).
2. In **`backend/.env`** set for example:

```env
OPENAI_BASE_URL=http://127.0.0.1:11434/v1
OPENAI_MODEL=gemma2:2b
OPENAI_API_KEY=not-needed
```

3. If **tiering** fails with an error about **`response_format`** / **JSON mode**, set:

```env
OPENAI_USE_JSON_OBJECT=false
```

The prompt already asks for JSON-only; disabling `json_object` helps many local models (including smaller Gemma weights).

**Caveats:** quality and JSON reliability vary vs cloud models; you need enough **RAM/VRAM** for the chosen weight. Tailoring does not use `response_format`, so it usually works if chat completions work at all.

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

## Backend logging and token usage

When you run **`uvicorn`** in a terminal, you should see:

- **`http |`** lines for each request (method, path, status, duration).
- **`llm_score_request` / `llm_tailor_request`** — model id, prompt hash prefix, input character sizes.
- **`openai_usage |`** — **`prompt_tokens`**, **`completion_tokens`**, **`total_tokens`** from OpenAI’s response (when the API returns usage).
- **`llm_score_raw_preview`** — first ~800 characters of the model’s JSON text (tiering).
- **`llm_tailor_output`** — character count and a short preview of the tailored Markdown.

Set **`LOG_LEVEL=DEBUG`** in `backend/.env` (field `log_level` in settings) for more verbose logging from libraries (often noisy). Default is **`INFO`**.

**If you only see startup lines:** application logs use the **`app.*`** loggers with a dedicated stderr handler. After you see `Migrations complete — API ready`, trigger **`GET /health`** or use the UI — you should see **`http | GET /health | 200 | …ms`**. LLM lines appear only after **Score** or **Tailor**.

With **`uvicorn --reload`**, the **worker** process prints app logs; if output looks stuck after Alembic, wait for **`Migrations complete — API ready`** or check the terminal for a migration error.

To persist usage per job in the database (not just logs), that would be a small follow-up: store `usage` JSON on `job_scores` / `resume_versions` when recording each LLM call.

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
