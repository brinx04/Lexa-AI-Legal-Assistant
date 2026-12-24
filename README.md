# Lexa — understand what you're agreeing to

Lexa reads anything that can commit you to something — contracts and offer letters, but also checkout pages, HR emails,
privacy notices, permission prompts and screenshots — and finds the **obligations, charges, rights, restrictions,
waivers and consent-by-silence** hiding in them. Every finding quotes the source, and Lexa **verifies that quote exists
in the text before showing it**.

- **Any input** — PDF (with per-page OCR for scans), DOCX (incl. tables), `.eml`, images, pasted text, public URLs
- **Evidence-linked findings** — 19 kinds of legal signal, each tied to verified character ranges in the source
- **Attention, not a score** — *needs your attention / worth a closer look / good to know*, computed in code from six
  severity dimensions and kept separate from the model's confidence
- **Questions to ask** — plain-English consequences, what's unclear, and what to ask the other side
- **Ask Lexa** — hybrid (vector + full-text) retrieval over this document only, answers with clickable citations
- **Compare** — read 2–5 documents together for conflicts, dependencies and gaps, quoting both sides
- **Things to keep track of** — deadlines, renewals and payments collected across all your documents
- **Real-time** — pipeline stages streamed Kafka → Go → SSE, with a polling fallback

> Lexa explains what material appears to commit you to. It does not give legal advice.

---

## Architecture

```mermaid
flowchart LR
    subgraph client [Browser]
        UI[Next.js UI]
    end

    subgraph edge [Next.js server]
        PROXY["/api/proxy — injects API key + user identity"]
        EVPROXY["/api/events — streaming SSE proxy"]
    end

    subgraph core [Backend]
        API[FastAPI]
        REDIS[(Redis)]
        WORKER[Celery worker<br/>LangGraph agents + OCR]
        PG[(Postgres)]
        QD[(Qdrant)]
    end

    subgraph events [Event backbone]
        KAFKA[[Kafka<br/>lexa.document.events ×3 partitions]]
        NOTIFIER[Go notifier<br/>SSE hub]
    end

    subgraph obs [Observability]
        PROM[Prometheus]
        GRAF[Grafana]
        JAEGER[Jaeger traces]
    end

    UI --> PROXY --> API
    UI -. EventSource .-> EVPROXY -.-> NOTIFIER
    API --> PG & REDIS
    REDIS --> WORKER
    WORKER --> PG & QD
    API & WORKER -- produce --> KAFKA
    KAFKA -- consume --> NOTIFIER
    API & NOTIFIER -- /metrics --> PROM --> GRAF
    API & WORKER -- OTLP spans --> JAEGER
```

**Event flow** — every document emits an ordered stream (keyed by `document_id`, so one document's events always share a partition):

`document.uploaded → document.processing.started → document.stage.changed* → document.processing.completed | document.processing.failed`

The API and worker are pure producers; they don't know who consumes. Every copy of the Go notifier reads every event and pushes it over SSE to the right user's browser ([why there is no consumer group](docs/decisions/003-live-updates.md)). Events carry IDs and a hashed user key, never an email or file name. If the notifier is down, the browser polls every 10 seconds; while connected it still checks every 30 seconds, in case events stop arriving.

### The reading pipeline

```
ingest:   sniff magic bytes → extract (PDF/OCR, DOCX, EML, image, URL) → delete original → segment
analyse:  understand → detect (parallel windows) → verify (deterministic) → assess ∥ gaps → finalize
index:    embed segments → Qdrant (owner-scoped payload) + Postgres full-text (GIN)
```

| Stage | What it does | Model? |
| --- | --- | --- |
| Segment | Structure-aware split into clauses/paragraphs with page numbers. Segments are exact slices of the source, so evidence offsets are stable. | No |
| Understand | Material kind, parties, the reader's likely position, jurisdiction (only if stated), key dates and amounts, referenced documents | Yes |
| Detect | Candidate signals across a 19-category taxonomy (`services/taxonomy.py`), each with a verbatim quote and explicitness (stated / implied / absent) | Yes |
| **Verify** | Locates every quote in the source (exact → normalized → ellipsis → fuzzy ≥ 0.86). **Unlocatable signals are dropped.** | No |
| Assess | Plain explanation, why it matters, what's unclear, questions to ask, six 0–3 severity dimensions | Yes |
| Gaps | What the material doesn't say that a reader in this position would expect (never escalates to "needs attention") | Yes |
| Finalize | Attention level computed in code (`services/scoring.py`), related findings linked, optional unverified further reading | No |

Every run is stored as a versioned `AnalysisRun` (pipeline + prompt version, model, token usage, timings), so re-reading
a document never overwrites history, and evaluation results are attributable to a specific pipeline version.

Why not more agents? Three model stages plus deterministic verification were enough to reach 100% verified evidence on
the eval set. Each extra LLM hop adds latency, cost and another place to hallucinate, without adding evidence.

### Security model

- **Ownership on every route.** Documents, sources, chat, compare and obligations resolve through
  `get_owned_document()`, which returns 404 (not 403) for anyone else's ID. Covered by `tests/test_api_isolation.py`.
- **The proxy requires a session.** `/api/proxy` refuses anonymous requests, injects the signed-in email (lower-cased),
  allowlists API roots and methods, and caps body size. (v1 forwarded anonymous requests with the service key.)
- **Uploads**: streamed with a size cap, type decided by magic bytes rather than extension, stored under a generated name,
  original deleted once its text is extracted.
- **URL fetching** is SSRF-safe: public IPs only, the resolved IP is pinned (no DNS rebinding), every redirect hop is
  re-validated, and size and time are capped.
- **Prompt injection**: document text is fenced and treated as data. Output is schema-constrained, and quotes must
  verify against the source.
- **Limits**: per-minute limits per user, plus daily limits per user and for the whole site, so nobody can run up the bill
  ([details](docs/decisions/004-limits-and-privacy.md)).
- **Your documents and Google**: text is analysed by Gemini. With an unpaid key, Google may use it to improve its products and
  people may read it, so in production Lexa refuses documents unless `SAMPLES_ONLY=false`. Set that only with a paid key, and
  don't put private documents into a local copy that uses a free one.
- Limits are keyed per user, not per IP, which behind a proxy would be global. The API key is compared in constant time.
  Production refuses to boot with a default key.

### Tech stack

| Layer | Tech |
| --- | --- |
| Frontend | Next.js 16 (App Router), TypeScript, Tailwind v4, NextAuth (Google OAuth), GSAP + ScrollTrigger, Lenis |
| API | FastAPI, SlowAPI rate limiting (per user), SQLAlchemy 2, Alembic migrations |
| AI pipeline | LangGraph (understand → detect → verify → assess ∥ gaps → finalize), Gemini structured output with model fallback, hybrid retrieval (Qdrant + Postgres FTS, RRF) |
| Async jobs | Celery + Redis, with a lease per document in Postgres so work survives a crashed worker ([details](docs/decisions/002-job-recovery.md)) |
| Event streaming | Apache Kafka (KRaft), partitioned topic, idempotent producer |
| Real-time push | Go microservice: Kafka → Server-Sent Events |
| Observability | Prometheus + Grafana (provisioned dashboard), OpenTelemetry → Jaeger |
| Deployment | Docker Compose (dev), Kubernetes manifests with HPA + probes (see [k8s/](k8s/)) |

---

## Getting started

### Prerequisites

- Docker Desktop
- Python 3.14 (3.12+ works) and Node 24+ (for host-run dev)
- Optional: Tesseract OCR + Poppler in PATH (scanned-PDF fallback)

### 1. Environment

```bash
cp .env.example .env                              # root — backend + compose
cp frontend/.env.local.example frontend/.env.local # frontend
```

Do this **once**. Both files are git-ignored. Copying an example over an existing file replaces every real value
with a placeholder, and the database password is fixed when the Postgres volume is first created.

Then replace the placeholders:

| Value | Put it in | How to get it |
| --- | --- | --- |
| `POSTGRES_PASSWORD`, `REDIS_PASSWORD` | root `.env` | choose strong values before the first `docker compose up` |
| `GEMINI_API_KEY` | root `.env` | [Google AI Studio](https://aistudio.google.com/apikey) |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | `frontend/.env.local` (and root `.env` for the compose `full` profile) | Google OAuth client, below |
| `NEXTAUTH_SECRET` | same as above | generate (command below) |
| `LEXA_SECRET_API_KEY` | **both** files, identical | generate (command below); a separate value from `NEXTAUTH_SECRET` |

Generate each secret separately (works on Windows, macOS and Linux):

```bash
node -e "console.log(require('crypto').randomBytes(32).toString('base64url'))"
```

**Google OAuth client** ([Google Cloud Console → APIs & Services → Credentials](https://console.cloud.google.com/apis/credentials)):

1. Create credentials → OAuth client ID → **Web application**.
2. Authorized JavaScript origin: `http://localhost:3000`
3. Authorized redirect URI: `http://localhost:3000/api/auth/callback/google`. For production, add
   `https://<your-domain>/api/auth/callback/google` and set `NEXTAUTH_URL` to that origin.
4. OAuth consent screen: while the app is in **Testing**, only the Google accounts listed as **test users** can sign in.
   Add yours, or publish the app.

Sign-in always opens Google's account chooser (`prompt=select_account` in `frontend/src/lib/auth.ts`), so a browser
signed in to several Google accounts never silently picks the last one.

The frontend reads its env files only at startup, so restart `npm run dev` after changing them. Restart the API and
worker after changing the root `.env`.

### 2. Infrastructure (one command)

```bash
docker compose up -d --build
```

That starts Postgres, Redis, Qdrant, **Kafka** (+ topic bootstrap), the **Go notifier**, **Jaeger**, **Prometheus**, and **Grafana** — everything except the Python/Node apps, which you run on the host for fast iteration.

### 3. Backend + worker (host)

```bash
cd backend
python -m venv venv && venv\Scripts\activate   # macOS/Linux: source venv/bin/activate
pip install -r requirements-dev.txt

alembic upgrade head                           # create/upgrade the schema (safe to re-run)
uvicorn app.main:app --reload                  # terminal 1 — API
celery -A celery_app worker --loglevel=info --pool=solo   # terminal 2 — worker (Windows needs --pool=solo)
```

### 4. Frontend (host)

```bash
cd frontend
npm ci
npm run dev
```

Open [http://localhost:3000](http://localhost:3000) for the public site, or go to `/app` after signing in. Add a document (or
one of the samples) and watch the pipeline stages advance live: that's Kafka → Go → SSE, not polling. The header badge
shows `Live` or `Polling`.

### Database migrations

The schema is managed by Alembic (`backend/migrations/`). The API container runs `alembic upgrade head` before starting,
under a Postgres advisory lock, so several replicas can start at once. `0001_baseline` matches the v1 schema exactly, and
`0002_evidence_model` adds the evidence tables in place, so existing v1 databases upgrade without data loss. v1 results
are still shown, labelled as coming from the earlier version.

### Tests and evals

```bash
cd backend
pytest -q                      # ingestion, segmenter, evidence matching, scoring, SSRF guard,
                               # pipeline logic, and cross-user isolation (SQLite + TestClient, no network)
python -m evals.run_evals      # real model calls: recall of expected findings, evidence verification rate,
                               # false alarms on a balanced control document, latency and token usage
```

The eval cases in `backend/evals/cases/` cover a subscription checkout, an employment offer, a rental leave-and-licence,
an HR email with implied acceptance, an app privacy notice, and a balanced mutual NDA (a control that should raise no
alarms).

### Fully containerized (production-like)

```bash
docker compose --profile full up -d --build
```

Runs everything — API, Celery worker, frontend, notifier — as containers.

### Kubernetes

Full manifests with autoscaling, probes, and an SSE-safe ingress live in [k8s/](k8s/) — see [k8s/README.md](k8s/README.md).

---

## Observability tour

| Where | What you'll see |
| --- | --- |
| [localhost:3001](http://localhost:3001) — Grafana (`admin`/`admin`) | Provisioned **Lexa — System Overview**: request rate, p95 latency, Kafka throughput by event type, live SSE clients, invalid events |
| [localhost:16686](http://localhost:16686) — Jaeger | One trace per upload: FastAPI request → Celery task → SQL queries → outbound HTTP, stitched across processes |
| [localhost:9090](http://localhost:9090) — Prometheus | Raw metrics: `http_requests_total`, `lexa_notifier_*` |
| `localhost:8000/metrics`, `localhost:8090/metrics` | Scrape endpoints (FastAPI, Go notifier) |

Useful Kafka commands:

```bash
# tail the live event stream
docker exec -it lexa-kafka /opt/kafka/bin/kafka-console-consumer.sh \
  --bootstrap-server localhost:9092 --topic lexa.document.events
```

---

## Project structure

```
Lexa/
├── backend/
│   ├── app/
│   │   ├── agents/          # LangGraph: nodes/ (understand, detect, verify, assess, gaps, finalize), prompts, schemas
│   │   ├── api/             # documents (+ obligations), chat, compare, serializers
│   │   ├── core/            # config, db, security (ownership), limiter, vector_db, telemetry
│   │   ├── models/          # Document, SourceSegment, AnalysisRun, Finding, Evidence, CrossAnalysis, Chat
│   │   ├── services/        # ingestion/, evidence, scoring, taxonomy, retrieval, llm, cross_document, kanoon, event_bus
│   │   └── workers/         # Celery: ingest → analyse → index, cross-document analysis
│   ├── migrations/          # Alembic (advisory-locked)
│   ├── tests/               # pytest, no network
│   ├── evals/               # model-in-the-loop evaluation cases + runner
│   └── Dockerfile           # one image, two roles: api / worker
├── notifier/                # Go: Kafka → SSE hub + metrics
├── frontend/
│   └── src/
│       ├── app/             # / (public site), /signin, /app (desk, d/[id] workspace, compare), /api/*
│       ├── components/
│       │   ├── marketing/   # editorial site: Hero (CSS-3D paper stack), PlainSight, Anatomy, sections
│       │   └── app/         # AppShell, Composer, workspace/ (SourceView, FindingCard, ReadingSummary, AskPanel)
│       ├── hooks/           # useDocumentEvents — SSE with polling fallback
│       ├── lib/             # API client, types, plain-language labels, samples, auth options
│       └── proxy.ts         # protects /app/*
├── docs/ROADMAP.md
├── infra/                   # Prometheus + Grafana provisioning
├── k8s/                     # namespace, deployments, HPA, ingress, secrets template
└── docker-compose.yml       # infra profile (default) + full profile
```

---

## Environment variables

| Variable | Where | Description |
| --- | --- | --- |
| `GEMINI_API_KEY` | root `.env` | Google Gemini key |
| `POSTGRES_*`, `REDIS_PASSWORD` | root `.env` | datastore credentials |
| `LEXA_SECRET_API_KEY` | both env files, identical | shared secret; Next.js proxy → FastAPI auth (FastAPI answers 401 on a mismatch) |
| `KAFKA_BOOTSTRAP_SERVERS` | root `.env` | `localhost:9094` host-run, `kafka:9092` in-cluster |
| `KAFKA_ENABLED` / `OTEL_ENABLED` | root `.env` | feature switches — app runs fine with both off |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | root `.env` | OTLP/HTTP collector (Jaeger) |
| `KANOON_API_TOKEN` | root `.env` | Indian Kanoon API (optional; shown only as unverified related reading) |
| `ENVIRONMENT` | root `.env` | `production` enforces a strong `LEXA_SECRET_API_KEY` |
| `LLM_MODEL_PRIMARY` / `LLM_MODEL_FALLBACK` | root `.env` | Gemini models for structured output |
| `QDRANT_COLLECTION` | root `.env` | segment vector collection (`lexa_segments_v1`) |
| `MAX_UPLOAD_MB` | root `.env` | upload size cap (default 15) |
| `ALLOWED_ORIGINS` | root `.env` | comma-separated CORS origins |
| `NEXTAUTH_URL`, `NEXTAUTH_SECRET` | `frontend/.env.local` (+ root `.env` for compose `full`) | site origin; secret that signs session cookies |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | `frontend/.env.local` (+ root `.env` for compose `full`) | Google OAuth web client; redirect URI `<NEXTAUTH_URL>/api/auth/callback/google` |
| `NOTIFIER_URL` | `frontend/.env.local` | Go notifier base URL for the SSE proxy |

---

### Design

The public site and the app share an editorial "annotated evidence" identity. The palette is paper `#F2EFE7`,
ink `#191B19`, vermilion `#B63D2E` (the editor's pencil, used only for annotations and things that need attention),
stone and moss. Type is Newsreader (serif) for reading, with IBM Plex Sans and DM Mono (slashed zeros) for the instrument side. The 17 design rules are in [docs/DESIGN.md](docs/DESIGN.md) and enforced in part by `npm run lint:design`. Motion runs only
under `prefers-reduced-motion: no-preference`, and the markup defaults to the finished state. The 3D is CSS 3D on real DOM
text rather than WebGL, so it stays sharp, accessible and selectable.

---

## License

MIT
