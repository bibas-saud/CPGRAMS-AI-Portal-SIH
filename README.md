# CPGRAMS AI Portal

An AI-assisted re-imagining of India's CPGRAMS public-grievance portal (pgportal.gov.in).
Citizens report grievances by **text chat** or a **simulated voice call** (browser mic, no
telephony), in **English or Hindi**. The agent classifies the complaint, asks targeted
follow-up questions, files it to the right department — and a live **priority engine**
(elevated by time and by duplicate/related reports) surfaces the pile-ups on an officer
dashboard.

Hackathon build — spec in [`AGENT.md`](AGENT.md).

## Stack

| Layer | Tech |
|---|---|
| Backend | Python · FastAPI · SQLAlchemy 2 · Pydantic v2 · Alembic |
| Database | Supabase Postgres 17 + **pgvector** (one DB for relational + vector data) |
| LLM / STT | Groq (`openai/gpt-oss-120b` chat+tools, `whisper-large-v3` STT) behind a provider-abstraction layer |
| Embeddings | Local `sentence-transformers` (`all-MiniLM-L6-v2`, 384-dim, offline) |
| TTS | Browser `SpeechSynthesis` (client-side, zero cost) |
| Frontend | React 19 (Vite) + Tailwind CSS v4 + axios |

Swapping LLM/STT providers later = change `LLM_PROVIDER`/`LLM_MODEL` env vars + add one
adapter file in `backend/app/providers/`. Nothing else imports the Groq SDK.

## Project layout

```
backend/
  app/
    main.py, config.py, db.py
    knowledge/        # categories, targeted questions, dept map, priority rules (JSON, built FIRST)
    agent/            # orchestrator state machine, prompts, session store, schemas
    providers/        # LLMProvider/STTProvider ABCs + Groq adapters + factory
    services/         # complaint filing, summarizer, duplicate detector, priority engine, embeddings
    routers/          # /chat/*, /complaints/{id}, /officer/*
    scripts/seed_demo.py
  alembic/            # migrations (complaints table + pgvector)
frontend/
  src/
    api/client.js
    i18n/strings.json # bilingual static strings (never round-tripped through the LLM)
    pages/            # Chat.jsx · Call.jsx · OfficerDashboard.jsx
```

## Quick start

Prereqs: Python 3.13, Node 22, a Supabase project (pgvector is pre-packaged there), a Groq API key.

1. **Backend config** — `backend/.env` (copy from `.env.example`):

```
LLM_PROVIDER=groq
LLM_MODEL=openai/gpt-oss-120b
GROQ_API_KEY=gsk_...
STT_PROVIDER=groq
STT_MODEL=whisper-large-v3
EMBEDDING_MODEL=all-MiniLM-L6-v2
DATABASE_URL=postgresql+psycopg2://postgres.<ref>:<db-password>@db.<ref>.supabase.co:5432/postgres?sslmode=require
```
   URL-encode special chars in the password (`@` → `%40`).

2. **Backend**:
```
cd backend
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\alembic upgrade head
.venv\Scripts\python -m app.scripts.seed_demo --purge   # optional: demo dashboard data
.venv\Scripts\python -m uvicorn app.main:app            # default single worker (in-memory sessions!)
```

3. **Frontend**:
```
cd frontend
npm install
npm run dev        # http://localhost:5173
```

4. **One-time embedding warm-up** (already done in this repo's setup; first load takes
   a few minutes on cold start — do it *before* the demo, not during):
```
backend\.venv\Scripts\python -c "from app.services.embeddings import embed_text; embed_text('warmup')"
```

## The 5-step demo script

1. **Chat tab → हिंदी** → type
   *"मेरे इलाके में कल रात से बिजली गुल है, मैं एमजी रोड सेक्टर 4 में रहता हूँ"*
   → agent locks `electricity / power_outage`, gathers missing fields, reads back a Hindi
   summary → tap **हाँ, यह शिकायत दर्ज करें** → real `CRG-2026-XXXXX` + department + SLA.
2. **Call tab → English** → press-and-hold mic, speak the same complaint aloud →
   Whisper transcribes it ("I heard:" caption), agent replies and the browser speaks it.
3. **Officer Dashboard** → table sorted by live priority; point at the new complaint plus
   the seeded `electricity` cluster (10d waiting, **dup 2**) — priority visibly rises when
   similar complaints pile up.
4. Click a row → full transcript (citizen's own words, even Hindi), collected fields,
   AI summary in English, linked complaints, "possibly related — review" badge.
5. Status flow: `filed → in_progress → resolved` (forward-only).

## API

| Endpoint | Method | Purpose |
|---|---|---|
| `/health` | GET | liveness |
| `/chat/session` | POST | `{language}` → in-memory session `{session_id, stage}` |
| `/chat/message` | POST | `{session_id, text}` → `{reply, stage, category_chips?}` |
| `/chat/category` | POST | deterministic chip lock (no LLM) |
| `/chat/audio` | POST | multipart `file` + `session_id` → STT → `{reply, stage, user_text}` |
| `/complaints/{id}` | GET | citizen status lookup |
| `/officer/complaints` | GET | dashboard list, live-priority desc, `?department=` filter |
| `/officer/complaints/{id}` | GET | detail: transcript, fields, summary, links |
| `/officer/complaints/{id}/linked` | GET | linked complaint briefs |
| `/officer/complaints/{id}/status` | PATCH | `filed → in_progress → resolved` only |

## How the interesting parts work

- **Knowledge documents, not RAG** — the 10 categories, per-category question sets,
  department map and priority rules are finite JSON the LLM sees in its system prompt;
  category/subcategory ids from function calls are validated server-side against the JSON
  (the model can never invent one). After 2 failed clarifying rounds the UI escalates to
  10 clickable category chips — a deterministic, LLM-free escape hatch.
- **Language is a toggle, not a guess** — the session language is set server-side up
  front; every LLM turn is instructed to *understand* Hinglish but *reply only* in the
  selected language. Whisper gets the explicit `language` param instead of auto-detect.
- **English-normalized summaries only for embeddings** — a Hindi complaint becomes
  `"Power outage, MG Road Sector 4, Pune"` before embedding, so EN and HI complaints about
  the same issue cluster together. The original transcript is stored untouched as the
  record of truth; the officer always sees it labelled as AI-generated summary vs citizen's words.
- **Duplicate detection** — metadata filter (category + normalized `pincode_or_area`)
  *before* the pgvector cosine search; top match within 0.15 distance links the new
  complaint to a **canonical primary** (only the primary's `linked_count` grows, so a
  3-complaint chain can't double-count). Nothing is ever merged — officers review.
- **Priority engine** — `base_priority` (category weight + keyword severity, scanning both
  EN and HI keyword lists) is frozen at filing; `live_priority` = base + time-decay
  (capped) + duplicate boost (capped), recomputed on every dashboard read. No cron.

## Known limitations (deliberate, demo-scoped)

1. **No auth on `/officer/*`** — closed-room demo decision; a real deployment needs an
   officer login and audit trails.
2. **Sessions live in process memory** — run uvicorn with the default single worker
   (don't pass `--workers`). A backend restart loses conversations that never filed;
   filed complaints are durable in Postgres.
3. **Mic requires a secure context** — `localhost` is fine; demoing from a phone needs
   `https` (e.g. `vite --host` behind a tunnel).
4. **Hindi TTS** — if no `hi-IN` voice is installed, Hindi replies are read with the
   default voice (mispronounced, not broken). Install an Hindi voice on the demo machine
   beforehand for best results.
5. **Duplicate threshold (0.15 cosine distance)** is a starting value — tune with real data.
6. First embedding-model load is slow on Windows (AV scanning); warm up before demoing.
7. Status transitions are forward-only; there's no reopen/withdraw flow.

## Tests

```
cd backend
.venv\Scripts\python -m pytest tests -v        # unit + live-DB integration (Supabase)
# live-provider suites (need GROQ_API_KEY): tests/test_providers_live.py, test_chat_live.py, test_filing_live.py
```
Frontend: `npm run lint` (oxlint) + `npm run build`.
