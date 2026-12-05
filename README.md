# CPGRAMS AI Portal

An AI-assisted re-imagining of India's CPGRAMS public-grievance portal
(pgportal.gov.in). Citizens report grievances by **text chat** or a **simulated
voice call** (browser mic, no telephony), in **English or Hindi**. The agent
classifies the complaint, asks targeted follow-up questions, files it to the
right department — and a live **priority engine** (elevated by time and by
duplicate/related reports) surfaces the pile-ups on an officer dashboard.

Hackathon build — original product spec in [`AGENT.md`](AGENT.md).

## Live deployment

Deployed on Render from this repo (Blueprint: `render.yaml`):

- **App:** https://cpgrams-ai-portal-bibas.onrender.com
- **API:** https://cpgrams-ai-api-bibas.onrender.com
- **Health:** https://cpgrams-ai-api-bibas.onrender.com/health

> The API is on Render's free plan. A GitHub Actions keep-alive workflow
> (`.github/workflows/keepalive.yml`) pings `/health` every 10 minutes so it
> usually stays warm; if it does sleep, the first request wakes it in ~1 minute.

## Features

- **Bilingual intake** — explicit English/हिंदी toggle; the agent understands
  Hinglish but replies only in the selected language.
- **Structured conversation** — category/subcategory detection, per-category
  follow-up questions, deterministic category chips when classification is
  ambiguous, and a localized read-back confirmation card before filing.
- **Voice mode** — browser `MediaRecorder` → Whisper STT → the exact same
  orchestrator used by text chat; replies are spoken with browser TTS. Very
  short clips are caught client-side instead of surfacing a server error.
- **Complaint tracking** — a Track tab looks up any `CRG-…` ID and shows status,
  department, SLA, due date, days waiting and a three-step timeline.
- **Smart routing** — every category maps to a department and an SLA.
- **Duplicate/related detection** — English-normalized summaries are embedded
  and searched with a category + area metadata filter; related complaints are
  linked to a canonical primary and flagged for officer review, never merged.
- **Live priority engine** — `base_priority` is frozen at filing;
  `live_priority = base + time waiting (capped) + linked duplicates (capped)`,
  recomputed on every dashboard read.
- **Officer dashboard** — priority-sorted queue with live stats, search,
  department/status filters, a responsive card view on mobile, full transcript,
  labeled collected fields, AI summary, linked complaints, and forward-only
  status updates (`filed → in_progress → resolved`).
- **Production-minded UX** — warm/cold-start loading states, friendly retries,
  human-readable stage progress, structured success cards with copy + track
  actions, and a mobile bottom navigation bar.

## Architecture

```text
┌─────────────────────┐        ┌──────────────────────────────────────┐
│   React Frontend    │        │              FastAPI Backend         │
│                     │        │                                      │
│  Chat UI  ──────────┼───────▶│ /chat/session  /chat/message         │
│  Call UI (mic)  ────┼───────▶│ /chat/audio → STT → same orchestrator│
│  Track complaint  ◀─┼────────│ /complaints/{id}                     │
│  Officer Dashboard ◀┼────────│ /officer/complaints  /officer/stats  │
└─────────────────────┘        │                                      │
                               │  Conversation agent (state machine)  │
                               │  Priority engine + duplicate finder  │
                               │  Providers: Groq LLM/STT (pluggable) │
                               └───────────────┬──────────────────────┘
                                               │
                                    ┌──────────▼──────────┐
                                    │ Postgres + pgvector │
                                    └─────────────────────┘
```

## Tech stack

| Layer | Tech |
|---|---|
| Backend | Python 3.13 · FastAPI · SQLAlchemy 2.0 · Pydantic v2 · Alembic |
| Database | Postgres + **pgvector** (Supabase, Render Postgres, or the bundled local PGlite server) |
| LLM / STT | Groq (`openai/gpt-oss-20b` or `gpt-oss-120b`, `whisper-large-v3`) behind a provider abstraction |
| Embeddings | Local `sentence-transformers` (`all-MiniLM-L6-v2`) with a stdlib hashing fallback for lean deployments |
| TTS | Browser `SpeechSynthesis` (client-side, zero cost) |
| Frontend | React 19 (Vite) · Tailwind CSS v4 · axios |

## Repository layout

```text
backend/
  app/
    main.py, config.py, db.py
    knowledge/        # categories, questions, department map, priority rules (JSON)
    agent/            # orchestrator state machine, prompts, session store, schemas
    providers/        # LLMProvider/STTProvider ABCs + Groq adapters + factory
    services/         # filing, summarizer, duplicate detector, priority engine, embeddings
    routers/          # /chat/*, /complaints/{id}, /officer/*
    scripts/seed_demo.py, backup.py   # demo data + JSON export/restore
  alembic/            # migrations (complaints table + pgvector)
  pglite/             # optional local Postgres + pgvector over the wire protocol
  requirements.txt    # full local install (includes sentence-transformers)
  requirements-render.txt  # lean deploy install (hashing embeddings, no PyTorch)
  render-start.sh     # migrate → seed once → uvicorn
frontend/
  src/
    api/client.js
    components/ui.jsx # shared icons, logo, badges, progress, states
    i18n/strings.json # bilingual static strings (never round-tripped through the LLM)
    pages/            # Chat.jsx · Call.jsx · Track.jsx · OfficerDashboard.jsx
.github/workflows/keepalive.yml  # keeps the free Render API warm
render.yaml           # Render Blueprint (Postgres + API + static site)
```

## Quick start (local)

Prerequisites: Python 3.13, Node 22+, and one of:
- a Postgres database with pgvector (Supabase/Render/self-hosted), or
- the bundled `backend/pglite` server (no Docker/Postgres install needed).

### 1. Database

**Option A — bundled PGlite (easiest):**

```powershell
cd backend/pglite
npm install
npm start
# listens on 127.0.0.1:5432, data in backend/pglite/data
```

Use `DATABASE_URL=postgresql+psycopg2://postgres:postgres@127.0.0.1:5432/postgres?sslmode=disable`.

**Option B — Supabase/Render Postgres:**

Create a database with the `vector` extension available, then use its
connection string, e.g.:

```text
DATABASE_URL=postgresql+psycopg2://postgres.<ref>:<password>@db.<ref>.supabase.co:5432/postgres?sslmode=require
```

URL-encode special characters in the password (`@` → `%40`).

### 2. Backend

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
# copy .env.example to .env and fill in GROQ_API_KEY, DATABASE_URL, OFFICER_PASSCODE
.\.venv\Scripts\python -m alembic upgrade head
.\.venv\Scripts\python -m app.scripts.seed_demo --purge   # optional demo data
.\.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

On Windows with Smart App Control, use `python -m alembic` / `python -m uvicorn`
because generated `.exe` shims may be blocked.

The first local embedding use downloads `all-MiniLM-L6-v2` (≈90 MB). Warm it up
before a demo:

```powershell
$env:HF_HUB_OFFLINE="0"
.\.venv\Scripts\python -c "from app.services.embeddings import embed_text; embed_text('warmup')"
```

### 3. Frontend

```powershell
cd frontend
npm install
npm run dev
# http://localhost:5173
```

If port 8000/5173 is busy, run the API on another port and create
`frontend/.env.local`:

```text
VITE_API_BASE=http://127.0.0.1:8001
```

and start Vite with `npm run dev -- --port 5174 --strictPort`.

## Environment variables

| Variable | Required | Purpose |
|---|---|---|
| `GROQ_API_KEY` | yes | Groq chat + Whisper access |
| `DATABASE_URL` | yes | SQLAlchemy Postgres URL (add `?sslmode=disable` for local PGlite) |
| `OFFICER_PASSCODE` | yes | Shared passcode for `/officer/*`; empty intentionally returns 503 |
| `LLM_PROVIDER` | no | `groq` (default) |
| `LLM_MODEL` | no | `openai/gpt-oss-20b` (recommended free tier) or `openai/gpt-oss-120b` |
| `STT_PROVIDER` / `STT_MODEL` | no | `groq` / `whisper-large-v3` |
| `EMBEDDING_MODEL` | no | `all-MiniLM-L6-v2` |
| `EMBEDDING_BACKEND` | no | `auto` (sentence-transformers) or `hash` (stdlib-only, Render free tier) |
| `SUPPORTED_LANGUAGES` | no | `en,hi` |
| `CORS_ORIGINS` | no | Extra comma-separated allowed origins (Render subdomains are allowed automatically) |

> **Groq free tier:** `gpt-oss-120b` is capped at 200k tokens/day. When exhausted
> the app degrades to a retryable "technical problem" message; `gpt-oss-20b` is
> a reliable drop-in for longer demos.

## Demo script

1. **Chat → हिंदी** → type
   *"मेरे इलाके में कल रात से बिजली गुल है, मैं एमजी रोड सेक्टर 4 में रहता हूँ"*
   → agent locks `electricity / power_outage`, gathers missing fields, reads back
   a Hindi summary → tap **हाँ, यह शिकायत दर्ज करें** → real `CRG-YYYY-XXXXX` +
   department + SLA.
2. **Call tab → English** → hold the mic, speak the same complaint → Whisper
   transcribes it ("I heard:" caption), the agent replies, and the browser speaks it.
3. Tap **Track this complaint** on the success card (or open the **Track** tab)
   → see the status timeline, department, SLA and expected resolution date.
4. **Officer Dashboard** → unlock with the `OFFICER_PASSCODE` configured for
   the API → live stats and a queue sorted by live priority;
   search or filter by department/status; compare the new complaint with the
   seeded electricity cluster — priority rises as similar complaints pile up.
   The queue auto-refreshes every 60 seconds.
5. Click a row/card → full transcript, labeled collected fields, AI summary in
   English, linked complaints, and the "possibly related — review" badge.
6. Status flow: `filed → in_progress → resolved` (forward-only).

## API

| Endpoint | Method | Purpose |
|---|---|---|
| `/health` | GET | liveness |
| `/chat/session` | POST | `{language}` → in-memory session `{session_id, stage}` |
| `/chat/message` | POST | `{session_id, text}` → `{reply, stage, category_chips?, confirmation?, filed_complaint?}` |
| `/chat/category` | POST | deterministic chip lock (no LLM) |
| `/chat/audio` | POST | multipart `file` + `session_id` → STT → `{reply, stage, user_text, confirmation?, filed_complaint?}` |
| `/complaints/{id}` | GET | citizen status: category names, status, SLA, due date, days waiting, timeline |
| `/officer/auth` | GET | validates the `X-Officer-Passcode` header (`200`/`401`/`503`) |
| `/officer/complaints` | GET | dashboard list, live-priority desc, `?department=` filter |
| `/officer/departments` | GET | distinct departments for the filter |
| `/officer/stats` | GET | totals by status, high-priority count, linked reports |
| `/officer/export` | GET | full JSON backup (all rows + embeddings) |
| `/officer/complaints/{id}` | GET | detail: transcript, labeled fields, summary, links |
| `/officer/complaints/{id}/linked` | GET | linked complaint briefs |
| `/officer/complaints/{id}/status` | PATCH | `filed → in_progress → resolved` only |
| `/officer/complaints/{id}/link/confirm` | POST | accept a duplicate suggestion |
| `/officer/complaints/{id}/link/reject` | POST | unlink a duplicate suggestion |

> All `/officer/*` routes except the auth check are protected: send
> `X-Officer-Passcode: <OFFICER_PASSCODE>`. Missing configuration returns `503`;
> a missing/wrong header returns `401`.

## How the interesting parts work

- **Knowledge documents, not RAG** — the 10 categories, per-category question
  sets, department map and priority rules are finite JSON in the system prompt;
  category/subcategory IDs from function calls are validated server-side. After
  two failed clarifying rounds the UI offers 10 clickable category chips — a
  deterministic, LLM-free escape hatch.
- **Language is a toggle, not a guess** — the session language is set server-side;
  every LLM turn understands Hinglish but replies only in the selected language.
  Whisper receives the explicit `language` parameter.
- **English-normalized summaries for embeddings** — a Hindi complaint becomes
  `"Power outage, MG Road Sector 4, Pune"` before embedding, so English and Hindi
  reports cluster together. The original transcript is stored untouched; the
  officer sees it labelled as an AI-generated summary vs. the citizen's words.
- **Duplicate detection** — metadata filter (category + normalized area/pincode)
  before the pgvector cosine search; top match within threshold links the new
  complaint to a canonical primary. Only the primary's `linked_count` grows, so a
  chain cannot double-count. Nothing is merged — officers confirm or reject.
- **Priority engine** — category weight + keyword severity (scans both English
  and Hindi keyword lists) is frozen at filing; time and duplicate boosts are
  added at read time. No cron.

## Testing

Fast unit/API suite (no database or live provider):

```powershell
cd backend
.\.venv\Scripts\python -m pytest tests/test_orchestrator.py tests/test_chat_router.py `
  tests/test_priority_engine.py tests/test_duplicate_detector_unit.py tests/test_knowledge.py -q
```

Database integration suite (best against Supabase/a real Postgres; if you use
the bundled PGlite shim, stop the dev API first to avoid concurrent test
connections):

```powershell
.\.venv\Scripts\python -m pytest tests/test_filing.py tests/test_link_review.py `
  tests/test_officer_api.py tests/test_complaints_router.py tests/test_seed.py -q
```

Live-provider suites (`test_providers_live.py`, `test_chat_live.py`,
`test_filing_live.py`) need a real `GROQ_API_KEY`.

Frontend:

```powershell
cd frontend
npm run lint
npm run build
```

Production smoke checks (run against the live Render URLs):

- API health `200`, dashboard stats and department endpoints return data.
- Citizen status lookup returns category names, SLA, due date and a 3-step timeline.
- English chat produced a structured confirmation card and filed a real
  `CRG-2026-75737`; the success card copied/tracked the ID.
- Desktop and 390 px mobile layouts were checked for the landing page, chat,
  voice landing, tracking and officer dashboard/detail drawer.
- Officer APIs return `401` without a passcode and `200` with it; the UI login,
  wrong-passcode error, unlock and sign-out flows were exercised.
- The protected export endpoint produced a full backup, and the CLI restored it
  idempotently (25 rows before and after).

## Deploy to Render

The repo includes a [`render.yaml`](render.yaml) Blueprint that creates:

1. a **Render Postgres** database (free, Singapore, pgvector is available),
2. a **Python web service** for the API (`backend/`, `requirements-render.txt`,
   `render-start.sh`),
3. a **static site** for the React app (`frontend/`, `npm ci && npm run build`).

### Blueprint flow

1. Push this repo to GitHub.
2. In Render: **New → Blueprint**, select the repo, and apply.
3. When prompted, set `GROQ_API_KEY` and `OFFICER_PASSCODE` (both marked
   `sync: false`).
4. After the static site is live, if you renamed services, update
   `VITE_API_BASE` in `render.yaml` (or the service's environment) to the API
   URL and redeploy the static site.

### What the deploy does

- `pip install -r requirements-render.txt` — no PyTorch/sentence-transformers,
  so the API fits in the 512 MB free instance.
- `bash render-start.sh`:
  - `alembic upgrade head` (creates the `vector` extension and `complaints` table),
  - `seed_demo --if-empty` (15 demo complaints on first boot only),
  - `uvicorn` bound to Render's `$PORT`.
- The frontend is built with `VITE_API_BASE=https://<api>.onrender.com`.
- CORS allows `*.onrender.com` plus localhost automatically.

### Free-tier caveats

- The API **spins down after 15 minutes** idle; a GitHub Actions keepalive pings
  `/health` every 10 minutes, and the frontend also warms it on load.
- A free Render Postgres **expires 30 days** after creation (upgrade to keep it).
  Use the backup flow below so no data is lost.
- In-memory chat sessions are lost when the API restarts; filed complaints are
  durable in Postgres.

### Backups and the 30-day free database

The officer dashboard has a protected **Export JSON** button. It downloads all
complaints, including embeddings, in a portable format.

Before the free database expires (or before migrating to Supabase/Neon/paid
Render Postgres):

```powershell
cd backend
.\.venv\Scripts\python -m app.scripts.backup export backups/cpgrams.json
# after creating the new database and running `alembic upgrade head`:
.\.venv\Scripts\python -m app.scripts.backup import backups/cpgrams.json
# or, to wipe the target first:
.\.venv\Scripts\python -m app.scripts.backup import backups/cpgrams.json --replace
```

`GET /officer/export` exposes the same payload behind the officer passcode.
Importing uses upserts, so running it twice is safe.

### Manual Render setup

If you prefer not to use the Blueprint:

| Resource | Setting |
|---|---|
| Postgres | Free / Singapore, then `CREATE EXTENSION vector;` |
| API web service | Python, root `backend`, build `pip install -r requirements-render.txt`, start `bash render-start.sh`, health `/health` |
| Static site | root `frontend`, build `npm ci && npm run build`, publish `dist`, rewrite `/* → /index.html` |

Set the API env vars from the table above plus `DATABASE_URL` from the Render
database's internal connection string. Set `EMBEDDING_BACKEND=hash`,
`LLM_MODEL=openai/gpt-oss-20b`, `GROQ_API_KEY`, and `OFFICER_PASSCODE` on the
API service. The officer dashboard will refuse to open until the passcode is set.

## Known limitations (deliberate, demo-scoped)

1. **Shared demo passcode** — `/officer/*` is protected by one passcode set via
   `OFFICER_PASSCODE`. A real deployment needs individual officer identity (SSO)
   and audit trails.
2. **Sessions live in process memory** — run a single worker; a restart loses
   conversations that never filed. Filed complaints are durable.
3. **Mic requires a secure context** — `localhost` is fine; demoing from a phone
   needs HTTPS (Render provides it).
4. **Hindi TTS** depends on an installed `hi-IN` voice; otherwise the default
   voice mispronounces but still reads the reply.
5. **Duplicate threshold (0.15 cosine distance)** is a starting value; tune with
   real data.
6. **Hashing embedding fallback** is a deployment compromise for 512 MB hosts;
   use `EMBEDDING_BACKEND=auto` with sentence-transformers for better semantic
   matching.
7. **Status transitions are forward-only**; there is no reopen/withdraw flow.
8. **Free Render Postgres expires after 30 days** — export a JSON backup from
   the dashboard and restore it into a new database, or move to a paid plan.

## Security

- `/officer/*` is closed by default: every route requires the
  `X-Officer-Passcode` header, and an unset `OFFICER_PASSCODE` returns `503`
  instead of exposing citizen data.
- The passcode is compared with `hmac.compare_digest` and stored only in
  `sessionStorage` by the frontend; the dashboard has an explicit sign-out.
- `backend/.env` contains the Groq key and officer passcode and is gitignored —
  never commit it.
- The Render Blueprint marks `GROQ_API_KEY` and `OFFICER_PASSCODE` as
  `sync: false`, so they are entered in the dashboard and not stored in Git.

## License

Hackathon project — no license file is included. Add one before redistributing.
