<!-- Keep this document in sync with CONTRIBUTING.pt-BR.md. -->

# Contributing to JobScouter

**English** | [Português (pt-BR)](CONTRIBUTING.pt-BR.md)

Thank you for considering contributing to JobScouter. This is an open source project for collecting tech job postings, reducing noise, and turning volume into decisions — and it gets better with outside contributors.

You don't need to be an expert to get started. The project was designed to be set up and used with the help of a coding assistant (Claude Code, Cursor, Copilot, Codex, Qwen, etc.), so treat the agent as a companion: it helps you understand the code, run commands, and write tests. You bring the context, curiosity, and judgment.

## Who it's for

- Developers, designers, product people, data practitioners, QA, support, and adjacent tech roles.
- People who are learning and want to contribute to a real project with a small scope.
- People who use coding assistants daily and want a project to practice with.
- People who simply want to use JobScouter to find jobs and report a bug or suggest an improvement along the way.

## Language

Issues, PRs, and comments can be written in **English (en-US)** or **Portuguese (pt-BR)**. We reply in the language the author used.

Issue and PR templates are bilingual (EN / pt-BR): fill them in using the language you prefer (or both).

## Ways to contribute

| Way | How to start |
|---|---|
| Report a bug | Open an issue using the **Bug report** template. |
| Suggest an improvement | Open an issue using the **Feature request** template. |
| Propose a new job source | Open an issue using the **New job source** (*Nova fonte de vagas*) template. |
| Propose a curated task | Open an issue using the **Contributor task** (*Tarefa para contribuidor*) template. |
| Implement an issue | Look for [`good first issue`](https://github.com/mhenrique94/jobscouter/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22) or [`help wanted`](https://github.com/mhenrique94/jobscouter/issues?q=is%3Aissue+is%3Aopen+label%3A%22help+wanted%22). |
| Improve documentation | Fix a typo, improve a guide, or write an example. |
| Add tests | Pick an uncovered behavior and write a test for it. |
| Review PRs | Leave constructive feedback on open PRs. |
| Spread the word | Share the project with people looking for jobs or looking to contribute. |

Code is not the only way to help. Well-written issues, screenshots, translations, and usage feedback are all valuable.

## Code of conduct

By participating, you agree to abide by our [Code of Conduct](./CODE_OF_CONDUCT.md). Be respectful, objective, and collaborative in issues, PRs, reviews, and discussions.

To report conduct issues, use the private channel described in the Code of Conduct itself.

## Before you start

1. Read the [README](./README.md) and this guide.
2. Search existing issues before opening a new one.
3. For small changes (bug fixes, tests, documentation), you can go straight to a PR.
4. For larger changes (new job source, refactoring, API contract changes), open a proposal issue first. This avoids duplicate work and aligns scope.
5. If you plan to pick up an issue, follow the [Claiming an issue](#claiming-an-issue) section.

## Claiming an issue

An open issue is not a reserved issue. To claim one:

1. Comment on the issue saying you want to work on it and wait for assignment. External contributors cannot self-assign; a maintainer will assign it to you.
2. Assignment reserves the issue for **7 calendar days**; when multiple assignees are present, each one is evaluated individually.
3. Within that window, open a **draft PR** or post a concrete progress update (what has been done and what the next step is).
4. Without a draft PR or progress update after 7 days, the automated routine (or a maintainer) removes the assignment and the issue becomes free again.
5. If you can no longer continue before then, leave a note on the issue so we can release it.

Issues with the `good first issue` or `help wanted` labels automatically receive a checklist comment when assigned.

While an issue is reserved, avoid opening a competing PR for the same task: comment first to coordinate.

## Automated follow-up routine

A GitHub Actions routine runs daily at 09:00 (`America/Sao_Paulo`) to keep pull requests and assigned issues moving. It only posts comments and updates labels/assignees; it never approves, reviews, merges, or closes issues.

- **Pull requests waiting for the author (`waiting-author`)**: after 7 days without a push or human author comment after an active `CHANGES_REQUESTED` review, the routine posts a bilingual reminder and adds the label. If there is still no author activity 7 days after that effective reminder (14 days in the normal flow), the PR is closed with a bilingual comment and `waiting-author` is removed. An approved PR that is behind the base branch (`BEHIND`) gets the 7-day reminder but is never closed automatically. Any new push or author comment resets the cycle and removes the label.
- **Pull requests waiting for a maintainer (`waiting-maintainer`)**: pending review, re-review after a push, merge-ready, or a workflow run awaiting approval trigger a reminder after 2 days, a second reminder 3 days after the first (5 days in the normal flow), then weekly reminders. Configured maintainers (`MAINTAINERS`) are mentioned, excluding the PR author. These PRs are never closed; when the action is completed, the label is removed and reminders stop.
- **Assigned issues (`waiting-assignee`)**: after 5 days without progress, the assignee gets a bilingual warning and the label is added. If there is still no progress 2 days after that effective warning (7 days in the normal flow), the assignee is removed with a bilingual comment; the issue stays open and becomes free again. A human comment from the assignee after assignment or an open linked PR authored by the assignee resets/exempts the clock. Multiple assignees are evaluated individually, and the label stays while at least one assignee is warned or suspended.
- **Linked issues**: when a PR is closed by inactivity, open issues linked to it (closing references) and assigned to the PR author are released with a bilingual comment, and only that author is unassigned. The issue stays open; issues with another open linked PR or `do-not-close` are skipped.
- **Exception**: items labeled `do-not-close` are ignored completely, including when they appear as a linked issue of a closed PR.
- **Suspension and bots**: a human maintainer comment after an effective reminder suspends automatic closing/release for that cycle. Bot comments, reviews, and assignees are ignored.
- **Manual preview**: maintainers can run `workflow_dispatch` with `dry_run=true` (the default) to preview planned actions without mutations.

## Development setup

### Requirements

- Python 3.11+
- Node.js LTS
- Docker with Docker Compose
- Git

### Option 1 — Docker Compose (recommended)

Starts db + backend + frontend + NGINX from a single entry point.

```bash
cp .env.example .env
# Edit .env: POSTGRES_PASSWORD is required by Compose.
# GEMINI_API_KEY is optional; without it, AI analysis is disabled.
docker compose up -d --build
```

Services:

- Dashboard: `http://localhost/`
- API via proxy: `http://localhost/api/v1`
- Swagger: `http://localhost/docs`

Verify:

```bash
curl -i http://localhost/
curl -i http://localhost/api/v1/jobs
```

Stop with:

```bash
docker compose down
```

### Option 2 — local, without the full stack

Backend:

```bash
make install   # creates .venv and installs dependencies
# On the first run, bootstrap may create .env and stop for review.
# Edit POSTGRES_PASSWORD and, if you want AI, GEMINI_API_KEY; run again.
make prepare   # starts db via compose and applies migrations
make run-back  # starts the API at http://localhost:8000
```

Frontend, in another terminal:

```bash
make install-front
make run-front  # Next.js at http://localhost:3000
```

Or both at once:

```bash
make run-dev
```

### Agent-assisted setup

If you use a coding assistant, paste a prompt like this:

```text
You are in the JobScouter repository (Python/FastAPI + Next.js).

Read README.md, CONTRIBUTING.md, and AGENTS.md before acting.
Do not commit .env or the docs/ folder.

My goal is: <describe your contribution in one sentence>.

Before editing:
1. confirm that main is up to date;
2. find the related files and tests;
3. propose a short plan.

Afterwards:
4. implement the smallest change that solves the problem;
5. add or update tests;
6. run make lint-check and make test; if touching the frontend, run make lint-front;
7. show the diff and a summary of what was verified.

If anything is ambiguous, ask before implementing.
```

`AGENTS.md` contains the technical map, commands, and conventions that the agent should follow.

## Project map

Data flow:

```text
Scrapers → Idempotent ingestion → Static filters → AI analysis → FastAPI API → Next.js Dashboard
```

Main structure:

```text
src/jobscouter/
├── api/            # FastAPI app, dependencies, and routes
│   ├── main.py
│   └── routes/     # jobs, config, control
├── core/           # Configuration and logging
├── db/             # SQLModel models and sessions
├── scrapers/       # BaseScraper, RemoteOK, Remotar
├── services/       # Ingestion, filters, AI analysis, enrichment
├── schemas/        # Pydantic schemas
├── main.py         # Ingestion CLI (jobscouter-ingest)
└── analyze_main.py # Analysis CLI (jobscouter-analyze)

web/src/
├── app/            # Next.js pages (App Router)
├── components/     # Dashboard components
└── lib/api.ts      # API client

alembic/            # Database migrations
tests/              # Backend tests (pytest)
```

Where to make changes:

- API contract: `src/jobscouter/api/routes/` and `src/jobscouter/schemas/`.
- Filter rules: `src/jobscouter/services/filter.py` and `filters.yaml`.
- Ingestion and deduplication: `src/jobscouter/services/ingestion.py`.
- New job source: `src/jobscouter/scrapers/`.
- AI analysis: `src/jobscouter/services/analyzer.py`.
- Dashboard: `web/src/`.
- Migrations: `alembic/versions/`.

## Contribution workflow

1. Fork the repository (or use a branch on the repository if you have write access).
2. Update `main` and create a branch:

   ```bash
   git switch main
   git pull --ff-only
   git switch -c feat/short-name
   ```

3. Implement the change with the smallest possible scope.
4. Run local checks.
5. Make small commits with clear messages.
6. Open a PR using the template and link the issue (`Closes #N`).
7. Follow CI and respond to review comments.
8. After merge, delete the branch (if it still exists).

## Code standards

### Python

- Python 3.11+, FastAPI, SQLModel (SQLAlchemy 2.0).
- Linter and formatter: **Ruff**, `line-length = 100`.
- Tests: **pytest** with **pytest-asyncio** (`asyncio_mode = auto`).
- Application imports use `jobscouter.*` (`pythonpath` points to `src`); operational scripts under `scripts/` are imported directly (e.g. `community_followup`), with `scripts` also on `pythonpath`.
- Prefer small changes and explicit names.
- Do not alter unrelated behavior in the same PR.

### Frontend

- Next.js 15 (App Router), React 19, strict TypeScript, Tailwind CSS 4.
- shadcn-style components + `lucide-react`.
- ESLint with `eslint-config-next`.
- Frontend tests are not configured yet; there is a `help wanted` issue for this. If you plan to add tests, coordinate first to avoid duplicating setup.

### Quality commands

```bash
make lint        # Ruff with --fix and format (backend)
make lint-check  # Ruff without modifying files (ideal for CI)
make test        # pytest (backend)
make lint-front  # ESLint (frontend)
make test-front  # current frontend placeholder
make check       # lint-check + test + lint-front + test-front
```

To run a specific test:

```bash
make test ARGS='tests/unit/test_jobs_route.py::test_list_jobs_returns_paginated_response'
```

If `make` complains that the virtual environment does not exist, run `make install` first.

### Commits

The project follows [Conventional Commits](https://www.conventionalcommits.org/):

```text
type(scope): short description
```

Common types:

| Type | Usage |
|---|---|
| `feat` | New feature |
| `fix` | Bug fix |
| `docs` | Documentation |
| `refactor` | Refactoring without behavior change |
| `test` | Tests |
| `chore` | Maintenance, tooling, dependencies |
| `ci` | CI/CD |

Examples:

```text
feat(api): add source filter
fix(scraper): fix Remotar search fallback
docs(readme): reorganize quick start
test(filter): cover accented keywords
```

Keep commit messages short and imperative. One commit per logical change.

### Branches

```text
feat/short-change-name
fix/short-bug-description
docs/documentation-update
test/filter-coverage
```

## Adding a new job source

New job sources are among the most valuable contributions. The contract is small:

1. Open an issue with the **New job source** (*Nova fonte de vagas*) template to align beforehand.
2. Create `src/jobscouter/scrapers/<source>.py` inheriting from `BaseScraper`.
3. Implement `fetch_jobs(...)` and normalize each posting into `JobPayload`.
4. Register the source in both places:
   - `src/jobscouter/main.py` (CLI: `scrapers` dict, `--source`, and `source_labels`);
   - `src/jobscouter/api/routes/control.py` (API: `scrapers` dict and `Literal` type of the `source` parameter).
5. If the source has a configurable URL, add the variable to `src/jobscouter/core/config.py` and `.env.example`.
6. Write tests using `httpx.MockTransport` (see `tests/unit/test_remotar_scraper.py`).
7. Update `README.md` and `README.pt-BR.md` with the new source.

Minimal skeleton:

```python
from __future__ import annotations

from datetime import datetime

from jobscouter.schemas.job import JobPayload
from jobscouter.scrapers.base import BaseScraper


class MySourceScraper(BaseScraper):
    source_name = "my-source"

    async def fetch_jobs(
        self,
        limit: int | None = None,
        max_pages: int | None = None,
        keyword: str | None = None,
        checkpoint_date: datetime | None = None,
    ) -> list[JobPayload]:
        _ = max_pages
        payload = await self._get_json("https://api.example.com/jobs")

        jobs: list[JobPayload] = []
        for entry in payload:
            if limit is not None and len(jobs) >= limit:
                break

            jobs.append(
                JobPayload(
                    external_id=str(entry["id"]),
                    title=entry["title"],
                    company=entry["company"],
                    url=entry["url"],
                    source=self.source_name,
                    description_raw=entry.get("description", ""),
                    location=entry.get("location"),
                    salary=entry.get("salary"),
                    search_keyword=keyword,
                )
            )

        return jobs
```

If the source provides a publication date, map it to `created_at`; otherwise, it defaults to the collection timestamp.

Acceptance checklist for a new source:

- [ ] The source is registered in both the CLI and the API.
- [ ] Required fields (`title`, `company`, `url`, `source`) are validated.
- [ ] Postings missing minimum data are skipped with a log entry, without breaking the run.
- [ ] Tests cover normal response, empty response, and HTTP error.
- [ ] Environment variable (if any) is documented.
- [ ] `README.md` and `README.pt-BR.md` list the new source.

## Bilingual documentation

Public and agent documentation uses **English as the primary language** (`<DOC>.md`) and **Portuguese (pt-BR) as secondary** (`<DOC>.pt-BR.md`) in the same directory:

- Keep the sync HTML comment on line 1 (`<!-- Keep this document in sync with <DOC>.pt-BR.md. -->` / `<!-- Mantenha este documento em sincronia com <DOC>.md. -->`).
- Keep the language switch right below the `#` title (`**English** | [Português (pt-BR)](<DOC>.pt-BR.md)` / `[English](<DOC>.md) | **Português (pt-BR)**`).
- Cross-document links must stay in the same language (`CONTRIBUTING.md` links to `CODE_OF_CONDUCT.md`; `CONTRIBUTING.pt-BR.md` links to `CODE_OF_CONDUCT.pt-BR.md`).
- Whenever you update a bilingual document or change public behavior, update both `<DOC>.md` and `<DOC>.pt-BR.md` together.

## Pull requests

Use the bilingual template at [`.github/pull_request_template.md`](./.github/pull_request_template.md) (fill it in English, Portuguese, or both). A good PR includes:

- problem context and issue link;
- what changed and why;
- how to validate (commands and steps);
- visual evidence when changing the dashboard;
- risks, impacts, and breaking changes;
- test and documentation checklist.

Best practices:

- If the change alters public behavior or covered docs, update both `<DOC>.md` and `<DOC>.pt-BR.md` together (for example, `README.md` and `README.pt-BR.md`).
- Keep the PR small and focused on a single goal.
- Draft PRs are welcome for early feedback.
- Do not force-push to a branch under active review without warning.
- If CI fails, fix it before requesting review.
- If you're unsure how to address a review comment, ask.

CI runs:

- `Backend (pytest)` — backend tests;
- `Frontend (npm test)` — current frontend placeholder;
- backend and frontend lint (Ruff + ESLint).

`main` requires a PR, 1 approval for external contributors, and the checks above. In addition:

- approvals are dismissed when new commits are pushed;
- the latest push must be approved by someone else;
- the branch must be up to date with `main` before merging;
- all review threads must be resolved.

Maintainers with the admin role have bypass only for PR merges, never for direct pushes.

## Secret hygiene

- Never commit `.env`.
- In `.env.example`, use only placeholders (`CHANGE_ME_*`).
- Avoid sensitive defaults in `docker-compose.yml`.
- When pasting logs into issues/PRs, strip DSNs, keys, tokens, and authorization headers.
- If a secret is exposed, notify maintainers immediately for rotation. See [SECURITY.md](./SECURITY.md).

Quick check before opening a PR:

```bash
git diff -- .env .env.example docker-compose.yml
docker compose config
```

If any real credential value appears in the diff, remove it before pushing.

## Questions and ideas

- Use [GitHub Discussions](https://github.com/mhenrique94/jobscouter/discussions) for questions, ideas, and "how do I do X?".
- For bugs and proposals, use issues with the appropriate template.
- For security issues, use the private channel described in [SECURITY.md](./SECURITY.md).

Thank you for contributing. Every well-described issue, test, or documentation fix helps the project grow.
