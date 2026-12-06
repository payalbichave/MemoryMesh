# MemoryMesh: Conflict-Aware Long-Term AI Memory

MemoryMesh evaluates a fact before it changes what a user’s memory treats as current. It extracts structured facts, compares entity, attribute, context, value, time, and source provenance, then records a decision and its evidence. Explicitly dated replacements preserve the previous version. Undated contradictions are held for human review.

![Memory chat answering from verified memory and flagging a dispute](docs/screenshots/memory-chat.png)

![Accuracy benchmark: MemoryMesh 100% vs 52% for naive memory](docs/screenshots/accuracy-benchmark.png)

## What is implemented

**Highlights**

- **Memory chat.** Ask a question and get an answer from verified, currently valid facts, with sources. State something new and it goes through the same decision engine: duplicates are skipped, dated changes keep history, and a contradiction comes back as a choice (“Use MySQL” / “Keep Redis”) instead of a silent overwrite. Each answer also shows what a naive “latest note wins” memory would have said. With an OpenAI key the reply is phrased by the model from the verified records only.
- **Accuracy benchmark.** A reproducible test of 21 questions across 13 situations (dated upgrades, history recorded out of order, scheduled changes, environments, undated contradictions, noise). It runs in an isolated in-memory database with the deterministic engine and compares MemoryMesh with two naive strategies. Current result: MemoryMesh 100%, latest-matching-note 52%, best-keyword-match 52%. Every question and answer is shown in the app.
- **MCP server for AI agents.** `mcp/memorymesh_mcp.py` exposes `recall`, `remember`, `list_conflicts`, `resolve_conflict` and `memory_history`, so Claude or any MCP client can use MemoryMesh as long-term memory under the same rules. See [mcp/README.md](mcp/README.md).

**Platform**

- A React + TypeScript responsive workspace with a centered sign-in page (Google OAuth, email/password, and demo workspace), a first-login welcome introduction, and dedicated views for the overview, Memory chat (questions and new facts in one conversation), add memory, all memories, conflicts, temporal timeline, dependencies, memory graph, provenance, confidence, the accuracy benchmark, activity, settings, health, and help.
- A FastAPI service with user registration, PBKDF2 password hashes, expiring JWT access tokens, account-scoped data, request validation, upload limits, CORS allowlists, rate limits on login/registration/writes, and safe client errors.
- SQLAlchemy persistence for users, sources, memories, conflicts, graph relations, dependencies, and activity. PostgreSQL is the Compose database; SQLite is supported for local setup and tests.
- Bitemporal memory fields (`recorded_at`, `valid_from`, `valid_to`, `superseded_at`) with correction records and history. The API marks when a current start is inferred from record time; if a later explicit update is dated earlier, the prior fact’s start becomes unknown while its end is set to the explicit transition date.
- Rule-based extraction and decision logic. An explicit effective date can trigger temporal replacement. Exact duplicates are rejected from active memory and kept in the audit log. Different contexts coexist. An undated contradiction creates a pending conflict.
- User-scoped entity aliases can be managed from Settings. Aliases normalize future submissions and questions to a known canonical entity; names that already have memories as a separate entity are blocked from automatic merging.
- Explainable confidence factors from source reliability, extraction certainty, corroboration, verification, and contradiction. Recency is not a confidence factor.
- Relational graph relationships rendered from live records (PostgreSQL for Compose, SQLite locally). Neo4j is intentionally optional and not required.
- A structured retrieval API that observes entity, attribute, context, validity, and unresolved conflicts. Optional OpenAI extraction refinement is used only for ambiguous rule extraction. Optional OpenAI embeddings are stored as vectors and compared within the user’s records. Provider errors fall back to deterministic processing.
- TXT, text-based PDF, scanned-PDF OCR, and DOCX ingestion with line, page, or paragraph references. Scanned pages use bounded Tesseract OCR when its executable is available.
- An idempotent demonstration seed that writes through the same processor used by the API.

## Architecture

```text
React / TypeScript / Tailwind / Cytoscape
                 │ Bearer JWT, JSON, multipart
                 ▼
        FastAPI application
   auth · extraction · decisions · retrieval
     provenance · graph · dependencies
                 │ SQLAlchemy transactions
                 ▼
       PostgreSQL (Compose) / SQLite (local)
```

Core memory decisions do not depend on RAG, an LLM, Neo4j, or an embedding provider. Optional OpenAI services refine ambiguous extraction and add cosine-based semantic retrieval when configured. The relational graph is the always-available graph implementation.

### Memory decision rules

| Relationship | Action | Behavior |
|---|---|---|
| `EXACT_DUPLICATE` | `REJECT` | Keep an audit record; avoid another active copy. A different source can corroborate the existing memory. |
| `TEMPORAL_UPDATE` | `REPLACE` | Close the previous validity interval at the explicit effective date, preserve its record, and link the new version. Future changes remain future-dated. |
| `CONTEXT_DIFFERENCE` | `COEXIST` | Keep both context-specific records. |
| `PARTIAL_UPDATE` | `MODIFY` | Merge compatible list-like values and preserve the prior version. |
| `VALUE_CONTRADICTION`, `SOURCE_CONFLICT`, `UNCERTAIN` | Pending review | Keep competing claims visible and ask a user to resolve them. |
| `UNRELATED` | `COEXIST` | Preserve compatible, unrelated facts. |

Source provenance and decision evidence are stored with every processed statement. The four user resolution actions are Accept new information, Keep existing information, Keep both, Modify existing memory, and Reject new information.

## Prerequisites

- Python 3.12 or newer (the checked-in backend dependencies also installed under Python 3.14 during local verification)
- Node.js 22 or newer and npm
- PostgreSQL 16+ for deployment, or SQLite for local development
- Docker Desktop with its daemon running for the Compose path
- Optional OpenAI API key for ambiguous extraction refinement and hosted embeddings

## Local installation (SQLite)

From the repository root in PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\python -m pip install -r backend\requirements.txt
Copy-Item backend\.env.example backend\.env
Set-Location backend
..\.venv\Scripts\python -m alembic upgrade head
..\.venv\Scripts\python seed.py
..\.venv\Scripts\python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Open a second terminal:

```powershell
Set-Location frontend
npm install
Copy-Item .env.example .env.local
npm run dev
```

Visit [http://localhost:5173](http://localhost:5173). API documentation is at [http://localhost:8000/docs](http://localhost:8000/docs), and system health is at [http://localhost:8000/api/health](http://localhost:8000/api/health).

The idempotent demo account is `demo@memorymesh.com` / `MemoryMesh!2026`. Change the demo password before exposing a seeded environment. You can also create an isolated account from the landing page.

## Docker Compose (PostgreSQL)

Copy `.env.example` to `.env`, replace `JWT_SECRET` with a long random value, and set `OPENAI_API_KEY` only if you want the optional hosted features. Then:

```powershell
docker compose up --build
```

Compose publishes the UI at [http://localhost:8080](http://localhost:8080), the API at port `8000`, and PostgreSQL at port `5432`. The backend waits for the database health check, runs Alembic migrations, and then starts FastAPI. To load the demonstration account:

```powershell
docker compose exec backend python seed.py
```

The PostgreSQL data lives in the `memorymesh_pgdata` named volume. Do not use the local example JWT secret in an internet-facing deployment.

## Environment variables

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | `sqlite:///./memorymesh.db` locally or `postgresql+psycopg://…` for PostgreSQL |
| `JWT_SECRET` | Signing secret for access tokens; use a long random secret in production |
| `JWT_ALGORITHM`, `ACCESS_TOKEN_MINUTES` | JWT algorithm and expiry |
| `CORS_ORIGINS` | Comma-separated browser origins allowed by the API |
| `FRONTEND_URL`, `BACKEND_URL` | Public frontend and backend URLs |
| `OPENAI_API_KEY`, `OPENAI_MODEL` | Optional OpenAI Responses API extraction refinement |
| `EMBEDDING_MODEL` | Optional OpenAI embeddings model; set `disabled` to turn embeddings off |
| `MAX_UPLOAD_BYTES` | Document upload size cap (default 10 MiB) |
| `RATE_LIMIT_PER_MINUTE` | Per-client limit on authentication and write endpoints |
| `OCR_ENABLED`, `TESSERACT_CMD`, `OCR_LANGUAGE` | Enable OCR and select the Tesseract executable and language |
| `OCR_DPI`, `OCR_TIMEOUT_SECONDS`, `MAX_OCR_PAGES`, `OCR_MAX_PIXELS` | Bound OCR resolution, duration, pages, and raster memory |
| `SEED_DEMO` | Reserved deployment flag; run `python seed.py` explicitly to initialize demo records |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | Compose database credentials |
| `VITE_API_URL` | Browser-visible backend base URL, baked into the frontend build |

Use `backend/.env.example` for native backend development and root `.env.example` for Compose. The Docker backend installs English Tesseract. On Windows, install Tesseract separately and set `TESSERACT_CMD` to its executable path if it is not on `PATH`. Keep all populated `.env` files out of version control.

## Database and migrations

The initial Alembic migration creates these tables:

- `users`: account identity, password hash, user preferences
- `sources`: provenance type, name, reference, author, reliability, metadata
- `memories`: entity, entity type, attribute/value, context, confidence explanation, optional embedding, source, status, bitemporal timestamps, metadata
- `conflicts`: competing memory IDs, relationship, evidence, recommendation, review and resolution history
- `relations`: persisted graph edges such as `MEMORY_SUPERSEDES_MEMORY`, `MEMORY_CONTRADICTS_MEMORY`, and `MEMORY_SUPPORTED_BY_SOURCE`
- `entity_aliases`: account-scoped alternate names that map new statements and questions to a known canonical entity
- `dependencies`: parent/dependent memory links and revalidation state
- `activities`: user-scoped audit trail

Run `alembic upgrade head` from `backend/`. New schema changes should be added as Alembic revisions. `create_all` also runs on app startup as a convenience for an empty local database; Compose runs the migration first.

## Demonstration walkthrough

Click **Open demo workspace** on the sign-in page (or sign in as `demo@memorymesh.com`). The sample data covers one dated upgrade, two open contradictions, two environments, and two dependencies.

1. **Memory chat**: ask “What database does the production database use?”. The answer says it is disputed and names both values with their sources, while the yellow box shows the confident (and wrong) answer a naive memory would give.
2. Ask “What Python version did the staging server use previously?”. MemoryMesh answers Python 3.11 from the history; naive memory repeats the latest note.
3. Type “The billing API uses Redis.”, then “The billing API uses MySQL.”. The second message is held for review with a choice; pick one and it is recorded.
4. **Accuracy benchmark**: show the 100% vs 52% comparison and open any row to see each approach’s answer.
5. **Conflicts**: compare the MongoDB and PostgreSQL claims side by side, with sources and confidence, and resolve one.
6. **Temporal timeline** and **Memory graph**: the staging server’s Python 3.11 → 3.12 change, production vs testing versions, and how sources and dependencies connect.
7. **Help & guide → Connect an AI agent**: the MCP server that gives the same memory to Claude or any other agent.

## API overview

Application data routes require `Authorization: Bearer <access_token>`. The public landing page, `/docs`, `/openapi.json`, `/api/health`, `/api/auth/register`, and `/api/auth/login` are unauthenticated.

| Area | Routes |
|---|---|
| Authentication | `POST /api/auth/register`, `POST /api/auth/login`, `GET /api/auth/me` |
| Memory | `POST /api/memories`, `GET /api/memories`, `GET /api/memories/{id}`, `GET /api/memories/{id}/history`, `POST /api/memories/{id}/correct`, `POST /api/memories/{id}/archive` |
| Documents | `POST /api/upload` (multipart TXT, PDF, DOCX) |
| Conflicts | `GET /api/conflicts`, `POST /api/conflicts/{id}/resolve` |
| Exploration | `GET /api/timeline`, `GET /api/sources`, `GET /api/graph`, `GET/POST /api/entity-aliases`, `DELETE /api/entity-aliases/{id}`, `GET /api/dependencies`, `POST /api/dependencies`, `DELETE /api/dependencies/{id}`, `POST /api/dependencies/{id}/revalidate`, `GET /api/analytics/confidence` |
| Retrieval & dashboard | `POST /api/search`, `GET /api/dashboard/stats`, `GET /api/activity` |
| Chat & evaluation | `POST /api/chat` (answers or learns, with citations and a naive baseline), `GET /api/benchmark` (isolated, deterministic accuracy comparison) |
| User/system | `GET /api/settings`, `PUT /api/settings`, `GET /api/health` |

FastAPI publishes schemas and interactive examples at `/docs` and `/openapi.json`. List endpoints use pagination or filters where appropriate; request bodies and path/query inputs are validated by Pydantic/FastAPI.

## Verification

Backend unit and API integration tests:

```powershell
Set-Location backend
..\.venv\Scripts\python -m pytest -q
```

Frontend production bundle:

```powershell
Set-Location frontend
npm run build
```

Browser workflow test (requires the API, Vite frontend, and Playwright Chromium; the tests create isolated accounts):

```powershell
npx playwright install chromium
npm run test:e2e
```

The browser tests create isolated accounts, verify dated memory replacement and contextual retrieval, create and resolve a pending contradiction, exercise entity-alias management and alias-based search, teach and resolve a contradiction through Memory chat, open the benchmark, and check the conflict workspace at mobile width. The seeded demo account remains available for manual walkthroughs.

## Capturing screenshots

Start the backend and frontend, sign into the demonstration account, and capture the **Overview**, **Memory chat**, **Conflicts**, **Accuracy benchmark**, and **Memory graph** screens at desktop width (about 1440 × 900). For responsive screenshots, use the browser’s device toolbar at 390 px and 768 px widths. The graph supports wheel zoom, drag pan, node selection, and filtering.

Current captures: [Overview](docs/screenshots/overview.png), [Memory chat](docs/screenshots/memory-chat.png), [Accuracy benchmark](docs/screenshots/accuracy-benchmark.png), [Conflicts](docs/screenshots/conflicts.png), [Memory graph](docs/screenshots/memory-graph.png), and [Memory chat on a phone](docs/screenshots/mobile-chat.png).

## Deployment notes

The included Compose stack uses PostgreSQL and Nginx-served static frontend assets. Before deploying, provide a production JWT secret, database credentials, exact CORS origins, and a browser-reachable `VITE_API_URL`; terminate TLS at a trusted reverse proxy or platform ingress. Back up the PostgreSQL volume, run Alembic migrations during release, and configure log collection and database monitoring. The service emits structured, credential-free logs and health-check responses.

## Known limits

- No Neo4j service is needed or included; the persisted relational graph (PostgreSQL in Compose, SQLite locally) is the supported implementation.
- Entity matching is intentionally conservative. It normalizes names and supports explicit aliases; memories already stored under separate names are never silently rewritten or merged.
- OpenAI embeddings are optional and stored in a JSON column for user-scoped cosine comparison. This is suitable for the demonstration and smaller workspaces; large installations should move vector storage to pgvector and add a background embedding queue.
- The LLM is used to refine a low-confidence extraction and, in Memory chat, to phrase answers from the verified records it is given. Conflict decisions and answer selection remain rule-based; the application will not return unsupported generated answers.
- The benchmark is built in and targets the situations MemoryMesh is designed for (dates, environments, contradictions). Sentences phrased very differently from the supported patterns are stored as plain notes unless an OpenAI key is configured.
- Document ingestion can OCR up to the configured page limit in scanned PDFs. OCR is optional and requires the Tesseract executable; if unavailable, image-only PDFs return an explicit service error and mixed PDFs report skipped pages. Uploaded content is split at lines/pages/paragraphs rather than analyzed as a whole-document narrative.
- OpenAI credentials and Docker daemon availability depend on the deployment environment. The deterministic application remains usable without either.

## Troubleshooting

- **Database URL error:** confirm `.env` is loaded from `backend/`, or check Compose uses the internal database host `db`.
- **Browser CORS error:** add the exact frontend origin (including port) to `CORS_ORIGINS`, then restart the backend.
- **Login rejected:** run the seed script from `backend/` and use the documented demo credentials, or create an account from the landing page.
- **LLM/embedding unavailable:** verify `OPENAI_API_KEY`; inspect `/api/health`. The structured rule engine remains active if the provider is missing or times out.
- **PDF has no extracted statements:** confirm `OCR_ENABLED=true` and that Tesseract is installed; set `TESSERACT_CMD` to its executable path if it is not on `PATH`. The upload error explains when OCR is disabled or its configured page limit is exceeded.
- **Compose cannot start:** ensure Docker Desktop is running and ports 5432, 8000, and 8080 are available.

