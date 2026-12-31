<!-- Keep this document in sync with QWEN.pt-BR.md. -->

# QWEN.md — JobScouter

**English** | [Português (pt-BR)](QWEN.pt-BR.md)

> This document is a legacy summary. The canonical source of instructions for agents is [AGENTS.md](./AGENTS.md); prefer it and keep both aligned.

## Overview

**JobScouter** is a complete system for collecting, filtering, and analyzing job postings with AI. The project solves the problem of searching jobs across multiple sources, reducing data noise, and turning volume into decisions.

### Main Components

| Component | Technology | Description |
|---|---|---|
| **Backend (Ingestion + API)** | Python 3.11+, FastAPI, SQLModel | Extensible scrapers, static filters, AI analysis (Gemini), REST API |
| **Frontend (Dashboard)** | Next.js 15, React 19, Tailwind CSS 4, TypeScript | Dashboard to view jobs, trigger syncs, and track analysis |
| **Database** | PostgreSQL 16 | Persistence for jobs and settings |
| **Reverse Proxy** | NGINX 1.27 | Unified routing (frontend + API + docs) |

### Architecture — Data Flow

```
Ingestion (Scrapers) -> deduplicates jobs by source/URL
       ↓
Analysis (Filter + AI) -> static filters + Gemini score
       ↓
API Service (FastAPI) -> exposes queries and sync triggers
       ↓
Dashboard (Next.js) -> UI to view and manage opportunities
```

### Available Scrapers

- **RemoteOKScraper** — connector for RemoteOK API
- **RemotarScraper** — connector for Remotar (Brazil)
- **BaseScraper** — base contract for new sources

### Core Services

- **JobIngestionService** — idempotent job persistence
- **JobFilterService** — keyword filters (include/exclude)
- **AIAnalyzerService** — AI compatibility and scoring (Gemini)
- **ProfileEnricher** — AI-powered search profile expansion

## Directory Structure

```
jobscouter/
├── src/jobscouter/       # Backend Python code
│   ├── api/              # FastAPI app and routes
│   │   ├── main.py       # Main FastAPI app
│   │   ├── deps.py       # DI dependencies
│   │   └── routes/       # API endpoints
│   ├── core/             # Config, logging, utilities
│   ├── db/               # SQLModel models and sessions
│   ├── scrapers/         # Scrapers (base, remoteok, remotar)
│   ├── services/         # Ingestion, filter, analyzer, profile_enricher
│   ├── schemas/          # Pydantic schemas
│   ├── main.py           # Ingestion CLI (jobscouter-ingest)
│   └── analyze_main.py   # Analysis CLI (jobscouter-analyze)
├── web/                  # Next.js frontend
│   ├── src/              # Components, pages, hooks
│   ├── package.json
│   └── ...
├── alembic/              # Database migrations
├── filters.yaml          # Filter configuration (keywords)
├── docker-compose.yml    # Full stack (db + backend + frontend + nginx)
├── Dockerfile            # Backend image
├── nginx.conf            # NGINX proxy configuration
├── Makefile              # Development commands
├── bootstrap.sh          # Backend setup (venv + db + migrations + uvicorn)
├── bootstrap-web.sh      # Frontend setup
└── dev-full.sh           # Full dev mode (local backend + frontend)
```

## Essential Commands

### Unified Deploy (Recommended)

```bash
cp .env.example .env
# Edit .env with your credentials (GEMINI_API_KEY, POSTGRES_PASSWORD)
docker compose up -d --build
```

Available services:
- **Dashboard**: `http://localhost/`
- **API**: `http://localhost/api/v1`
- **Swagger Docs**: `http://localhost/docs`

### Local Development (without full Docker Compose)

```bash
make run-back   # backend only (bootstrap + API)
make run-front  # frontend only
make run-dev    # local backend + frontend (db via compose)
make down       # stop compose services
```

### Code Quality

```bash
make lint       # ruff check + format (backend)
make test       # pytest (backend)
make lint-front # eslint (frontend)
make test-front # placeholder (frontend)
```

### Logs & Container Access

```bash
make logs       # all logs
make logs-back  # backend logs
make logs-front # frontend logs
make logs-nginx # nginx logs
make sh-back    # shell in backend
make sh-front   # shell in frontend
make sh-db      # shell in database
```

### Ingestion & Analysis CLIs (Standalone Mode)

```bash
jobscouter-ingest --source all --limit 20
jobscouter-ingest --source remoteok --keyword django --limit 10
jobscouter-analyze --limit 20
```

## Environment Variables

| Variable | Required | Default | Purpose |
|---|---|---|---|
| `APP_ENV` | No | `development` | Environment; `production` disables `/docs` |
| `DATABASE_URL` | Yes | `postgresql+psycopg://postgres:postgres@localhost:5432/jobscouter` | Database URL |
| `GEMINI_API_KEY` | Yes (for AI) | - | Gemini API key |
| `POSTGRES_PASSWORD` | Yes | - | PostgreSQL password |
| `NEXT_PUBLIC_API_BASE_PATH` | No | `/api/v1` | Relative API base path in frontend |

See `.env.example` for the full list.

## API Endpoints

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/v1/jobs` | Paginated job listing (`page`, `size`, `status`, `exclude_status`, `min_score`, `max_score`, `source`). Repeat `source` to match any listed source. |
| `POST` | `/api/v1/control/sync/ingest` | Trigger ingestion |
| `POST` | `/api/v1/control/sync/analyze` | Trigger analysis |
| `GET` | `/api/v1/config` | Get filter config |
| `PATCH` | `/api/v1/config` | Update filter config |

### Job Statuses

- `pending` — no include/exclude match
- `ready_for_ai` — passed filter, queued for AI
- `discarded` — rejected by excluded keyword
- `analyzed` — analysis complete

## Development Conventions

### Commits

The project uses **Conventional Commits**:

```
type(scope): short description
```

Types: `feat`, `fix`, `docs`, `refactor`, `test`, `chore`

### Branch Naming

```
feat/short-change-name
fix/short-bug-description
docs/documentation-update
```

### Python

- Linter/formatter: **Ruff** (`line-length = 100`)
- Tests: **pytest** with **pytest-asyncio** (auto mode)
- ORM: **SQLModel** (SQLAlchemy 2.0)
- Migrations: **Alembic**

### Frontend

- **Next.js 15** with App Router
- Strict **TypeScript**
- **Tailwind CSS 4**
- **shadcn** + **lucide-react** for components
- **ESLint** with `eslint-config-next`

### Main Branch Protection

`main` branch protected via GitHub Rulesets:
- Direct pushes blocked
- PR required
- CI must be green (backend + frontend tests)
- Require linear history (optional)

## Watchouts

1. **Secrets**: never commit `.env`. Use only placeholders in `.env.example`.
2. **Frontend tests**: `make test-front` is currently a placeholder — frontend tests are not configured yet.
3. **Filters**: `filters.yaml` controls search terms and include/exclude keywords.
4. **Continuous mode**: `jobscouter-ingest --continuous` enables recurring ingestion with cycle control.
5. **Production**: setting `APP_ENV=production` disables documentation endpoints and installs packages in non-editable mode.
