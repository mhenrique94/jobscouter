<!-- Keep this document in sync with AGENTS.pt-BR.md. -->

# AGENTS.md — JobScouter

**English** | [Português (pt-BR)](AGENTS.pt-BR.md)

## Overview

**JobScouter** is an end-to-end system for collecting, filtering, and analyzing job postings with AI.
Architecture: `Scrapers → Ingestion → Filters → AI (Gemini) → API → Dashboard (Next.js)`.

## Tech Stack

- **Backend**: Python 3.11+, FastAPI, SQLModel (SQLAlchemy 2.0), Alembic, Ruff, pytest + pytest-asyncio
- **Frontend**: Next.js 15 (App Router), React 19, TypeScript (strict), Tailwind CSS 4, shadcn + lucide-react
- **Database**: PostgreSQL 16
- **Proxy**: NGINX 1.27 (unified routing for frontend + API + docs)

## Dev Commands

```bash
# Full stack (recommended)
cp .env.example .env  # edit credentials
docker compose up -d --build

# Backend only
make install     # install deps (bootstrap.sh --install-only)
make prepare     # full backend setup (venv + db + migrations)
make run-back    # bootstrap + API (uvicorn on :8000)

# Frontend only
make install-front
make prepare-front
make run-front   # Next.js dev server

# Local dev (backend + frontend, db via compose)
make run-dev

# Down
make down        # docker compose down
```

### Code Quality

```bash
make lint        # ruff check --fix + format (src, tests, scripts)
make lint-check  # ruff check + format --check, without modifying files (CI)
make test        # pytest (use ARGS='path' for specific tests)
make lint-front  # eslint (frontend)
make test-front  # current placeholder: frontend tests not configured yet
make check       # lint-check + test + lint-front + test-front
```

### Logs & Container Access

```bash
make logs       # all compose logs
make logs-back  # backend logs
make logs-front # frontend logs
make logs-nginx # nginx logs
make sh-back    # shell in backend
make sh-front   # shell in frontend
make sh-db      # shell in database
```

## Community follow-up automation

- **Workflow:** `.github/workflows/community-followup.yml`
  - `schedule`: `0 12 * * *` (09:00 `America/Sao_Paulo`), gated by `vars.COMMUNITY_FOLLOWUP_ENABLED == 'true'`.
  - `workflow_dispatch`: boolean input `dry_run`, default `true`, runs even when the rollout variable is absent/false.
  - Minimal permissions: `contents: read`, `issues: write`, `pull-requests: write`, `actions: read`, `checks: read`, `statuses: read`.
  - Concurrency group `community-followup` without cancelling in-progress runs; checks out the default branch with `persist-credentials: false`.
- **Script:** `scripts/community_followup.py` (Python 3.11, standard library only); tests in `tests/unit/test_community_followup.py`.
- **Local CLI:** `python scripts/community_followup.py [--dry-run]`.
- **Environment/configuration:** `GITHUB_TOKEN` and `GITHUB_REPOSITORY` (required), `MAINTAINERS` (optional, default `@mhenrique94`, accepts comma/space-separated logins with or without `@`), `GITHUB_STEP_SUMMARY` (optional).
- **Required labels:** `waiting-author`, `waiting-maintainer`, `waiting-assignee`, `do-not-close`. Create them before enabling the routine; the script validates and exits non-zero without mutations if any is missing.
- **Rules and cadence:** documented in `CONTRIBUTING.md` → "Automated follow-up routine".

## CLI Tools

```bash
# Ingestion
jobscouter-ingest --source all --limit 20
jobscouter-ingest --source remoteok --keyword django --limit 10
jobscouter-ingest --continuous  # recurring mode with cycle control

# Analysis
jobscouter-analyze --limit 20
```

## Source Structure

- `src/jobscouter/` — Python package root
  - `api/` — FastAPI app (`main.py`), DI dependencies (`deps.py`), routes (`routes/`)
  - `core/` — Configuration, logging, utilities
  - `db/` — SQLModel models and sessions
  - `scrapers/` — BaseScraper, RemoteOKScraper, RemotarScraper
  - `services/` — JobIngestionService, JobFilterService, AIAnalyzerService, ProfileEnricher
  - `schemas/` — Pydantic schemas
  - `main.py` — Ingestion CLI (entry point: `jobscouter-ingest`)
  - `analyze_main.py` — Analysis CLI (entry point: `jobscouter-analyze`)
- `web/` — Next.js frontend (App Router, src/ structure)
- `alembic/` — Database migrations
- `tests/` — Backend tests (pytest)
- `filters.yaml` — Filter configuration (include/exclude keywords)
- `docs/` — Local planning artifacts (untracked; never commit)

## API Endpoints

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/v1/jobs` | Paginated listing (`page`, `size`, `status`, `exclude_status`, `min_score`, `max_score`, `source`). Repeat `source` to match any listed source. |
| `POST` | `/api/v1/control/sync/ingest` | Trigger ingestion |
| `POST` | `/api/v1/control/sync/analyze` | Trigger analysis |
| `GET` | `/api/v1/config` | Get filter config |
| `PATCH` | `/api/v1/config` | Update filter config |

**Exposed services (Docker deploy):**
- Dashboard: `http://localhost/`
- API: `http://localhost/api/v1`
- Swagger Docs: `http://localhost/docs` (disabled when `APP_ENV=production`)

## Environment Variables

- `.env` at repository root (never commit — use `.env.example`)
- **Required in Compose**: `POSTGRES_PASSWORD` (Compose fails without it)
- **Optional**: `GEMINI_API_KEY` (without it, AI analysis and term expansion are disabled)
- **Important**: `DATABASE_URL` (local), `DATABASE_URL_DOCKER` (Compose), `APP_ENV`, `NEXT_PUBLIC_API_BASE_PATH`
- See `.env.example` for the complete list with defaults

## Job Status Flow

```
pending → ready_for_ai | discarded → analyzed
```

- `pending` — no include/exclude match
- `ready_for_ai` — passed static filter, waiting for AI
- `discarded` — rejected by excluded keyword
- `analyzed` — AI analysis complete (with Gemini score)

## Important Quirks

- **pytest**: `pythonpath = ["src", "scripts"]` in `pyproject.toml` — imports are `jobscouter.*` / `community_followup`, never `src.jobscouter.*`
- **Ruff**: `line-length = 100`, targets `src`, `tests`, and `scripts`
- **`APP_ENV=production`**: disables `/docs`, installs non-editable packages
- **`make test-front`**: runs the current frontend placeholder; tests not configured yet
- **Backend entrypoint**: `jobscouter.api.main:app`
- **Frontend env vars**: `NEXT_PUBLIC_*` are build-time; changes require rebuild
- **Docker Compose**: container names are `jobscouter-backend`, `jobscouter-frontend`, `jobscouter-db`, `jobscouter-nginx`
- **NGINX**: reverse proxy unifies everything on `localhost` (frontend at `/`, API at `/api/v1`, docs at `/docs`)

## Bilingual Documentation

Public and agent documentation uses **English as the primary language** (`<DOC>.md`) and **Portuguese (pt-BR) as secondary** (`<DOC>.pt-BR.md`) in the same directory.

Covered pairs:
- `README.md` ↔ `README.pt-BR.md`
- `CONTRIBUTING.md` ↔ `CONTRIBUTING.pt-BR.md`
- `CODE_OF_CONDUCT.md` ↔ `CODE_OF_CONDUCT.pt-BR.md`
- `SECURITY.md` ↔ `SECURITY.pt-BR.md`
- `AGENTS.md` ↔ `AGENTS.pt-BR.md`
- `QWEN.md` ↔ `QWEN.pt-BR.md`
- `web/README.md` ↔ `web/README.pt-BR.md`

Rules:
1. **Sync comment on line 1**:
   - In `<DOC>.md`: `<!-- Keep this document in sync with <DOC>.pt-BR.md. -->`
   - In `<DOC>.pt-BR.md`: `<!-- Mantenha este documento em sincronia com <DOC>.md. -->`
2. **Language switch right below the `#` title**:
   - In `<DOC>.md`: `**English** | [Português (pt-BR)](<DOC>.pt-BR.md)`
   - In `<DOC>.pt-BR.md`: `[English](<DOC>.md) | **Português (pt-BR)**`
3. **Same-language navigation**: internal links between covered docs must stay in the current language (`*.md` links to `*.md`; `*.pt-BR.md` links to `*.pt-BR.md`).
4. **Update in pairs**: any change to public behavior, rules, or covered docs must update both `<DOC>.md` and `<DOC>.pt-BR.md` together.

## Commit Style

Conventional Commits: `type(scope): description`

Types: `feat`, `fix`, `docs`, `refactor`, `test`, `chore`

### Branch Naming

```
feat/short-change-name
fix/short-bug-description
docs/documentation-update
```

## Contribution Workflow

1. Read `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, and `SECURITY.md` before opening an issue or PR.
2. For code changes, create a branch from `main` and keep scope small.
3. Prefer issues with the `good first issue` label for your first contribution.
4. For a new job source, follow the step-by-step guide in `CONTRIBUTING.md` and open an issue with the **New job source** (*Nova fonte de vagas*) template.
5. Open a PR using the bilingual template in `.github/pull_request_template.md` (English, Portuguese, or both) and link the issue (`Closes #N`).
6. Wait for CI (backend + frontend) and maintainer review.
7. Questions and ideas: use GitHub Discussions.

### Definition of Done

- [ ] New or changed behavior has tests (or explicit justification in the PR).
- [ ] `make lint-check` and `make test` pass; `make lint-front` passes when frontend files change.
- [ ] No secrets, `.env`, or `docs/` artifacts were committed.
- [ ] Bilingual documentation pairs (`<DOC>.md` and `<DOC>.pt-BR.md`) are updated together whenever public behavior or covered docs change, preserving the sync comment, language switch, and same-language links.

## Branch Protection

`main` is protected via GitHub Rulesets:
- Direct pushes blocked; all changes go through PRs.
- 1 required approval for external contributors.
- Approvals are dismissed on each push; the latest push requires approval.
- Required checks: `Backend (pytest)` and `Frontend (npm test)`.
- Branch must be up to date with `main` before merging.
- Review threads must be resolved.
- Maintainers with admin role have bypass only for PR merges (never for direct pushes).
- Force push and deletion of `main` are blocked.

## Community Rules

- `CODE_OF_CONDUCT.md`: Contributor Covenant 2.1; conduct reports via the repository's private channel.
- `SECURITY.md`: never report vulnerabilities in a public issue; use GitHub Security Advisories.
- `CONTRIBUTING.md`: setup, standards, PR workflow, and new job source guide.
- Issues and PRs use bilingual templates (EN / pt-BR) in `.github/`; never commit `.env` or `docs/` artifacts.

## Watchouts

1. **Secrets**: never commit `.env`. Use `.env.example` with placeholders.
2. **Frontend tests**: `make test-front` may be a placeholder — check `web/Makefile`.
3. **Filters**: `filters.yaml` controls search terms and include/exclude keywords.
4. **Continuous mode**: `jobscouter-ingest --continuous` for recurring ingestion.
5. **Production**: `APP_ENV=production` disables docs and installs non-editable packages.
