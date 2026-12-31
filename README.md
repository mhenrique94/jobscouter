<!-- Keep this document in sync with README.pt-BR.md. -->

# JobScouter

**English** | [Português (pt-BR)](README.pt-BR.md)

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Node LTS](https://img.shields.io/badge/Node-LTS-339933?logo=node.js&logoColor=white)](https://nodejs.org/)
[![Next.js 15](https://img.shields.io/badge/Next.js-15-000000?logo=next.js)](https://nextjs.org/)
[![CI](https://img.shields.io/badge/CI-GitHub_Actions-2088FF?logo=githubactions&logoColor=white)](./.github/workflows/tests.yml)
[![License MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](./LICENSE)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](./CONTRIBUTING.md)
[![Good First Issues](https://img.shields.io/github/issues/mhenrique94/jobscouter/good%20first%20issue?label=good%20first%20issues)](https://github.com/mhenrique94/jobscouter/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22)
[![Code of Conduct](https://img.shields.io/badge/Code%20of%20Conduct-Contributor%20Covenant%202.1-4baaaa.svg)](./CODE_OF_CONDUCT.md)
[![Security Policy](https://img.shields.io/badge/Security-Policy-blue.svg)](./SECURITY.md)

## Overview

JobScouter solves a practical problem: collecting jobs from several sources, reducing data noise, and turning volume into decisions.

Instead of just downloading postings, it delivers a structured, filtered, AI-scored list.

- **Collection**: pluggable scrapers for each job source.
- **Filters**: include/exclude rules applied before the expensive analysis.
- **AI**: Gemini-powered fit scoring, with a summary for each job.
- **API and dashboard**: FastAPI and Next.js to query and track everything.

> Status: work in progress (pre-1.0). The API and schema may change; feedback is welcome.

## Who it's for

For people looking for technology jobs who want less noise during screening — engineering, design, product, data, QA, support, and adjacent areas. It was also designed for people who use a coding assistant: with an agent, you can clone, configure, and run the project without being an infrastructure expert, and the same agent helps you understand the code, run tests, and prepare a contribution.

## How it works

```text
Scrapers → Ingestion → Filters → AI (Gemini) → FastAPI API → Next.js Dashboard
```

- `BaseScraper` defines the contract for sources; `RemoteOKScraper` and `RemotarScraper` are the current connectors.
- `JobIngestionService` persists jobs idempotently.
- `JobFilterService` applies the static keyword filters.
- `ProfileEnricher` expands search terms before collection.
- `AIAnalyzerService` computes job fit and generates a summary per job.

Term expansion uses Gemini to add related frameworks and languages to the `search_terms`; generic concepts such as `backend` and `fullstack` are not expanded. Relevance validation still uses `include_keywords`, and without `GEMINI_API_KEY` the system continues with the original terms.

See the detailed project map in [CONTRIBUTING.md](./CONTRIBUTING.md#project-map).

## Running the project

```bash
cp .env.example .env
docker compose up -d --build
```

Before starting, replace the `CHANGE_ME_STRONG_PASSWORD` placeholder of `POSTGRES_PASSWORD` in `.env` and repeat the same password in `DATABASE_URL` and `DATABASE_URL_DOCKER`, the latter required by Compose and already filled in `.env.example`.

For local development:

```bash
make run-dev  # local backend + frontend (db via compose)
make check    # lint-check + test + lint-front + test-front
```

- Detailed setup: [CONTRIBUTING.md](./CONTRIBUTING.md#development-setup)
- Setup with a coding assistant: [CONTRIBUTING.md](./CONTRIBUTING.md#agent-assisted-setup)
- Quality commands: [CONTRIBUTING.md](./CONTRIBUTING.md#quality-commands)

## API

| Endpoint | Description |
|---|---|
| `GET /api/v1/jobs` | Lists jobs with pagination and filters |
| `POST /api/v1/control/sync/ingest` | Triggers an ingestion run |
| `POST /api/v1/control/sync/analyze` | Triggers the AI analysis |
| `GET /api/v1/config` | Reads the filter configuration |
| `PATCH /api/v1/config` | Updates the filter configuration |

```bash
curl "http://localhost/api/v1/jobs?page=1&size=20&status=analyzed&min_score=1&source=remoteok"
```

The `source` filter accepts one or more sources and is case-insensitive. To combine sources, repeat the parameter:

```bash
curl "http://localhost/api/v1/jobs?source=remoteok&source=remotar"
```

The `GET /api/v1/control/stream` endpoint exposes logs and task state over SSE for the activity panel, but returns 403 when `APP_ENV` is `production` or `prod`. Details in [web/README.md](./web/README.md#activity-streaming-sse).

Full contract and interactive testing of the endpoints at [http://localhost/docs](http://localhost/docs).

## Configuration

The project uses a root `.env`, created from [.env.example](./.env.example).

| Variable | Purpose |
|---|---|
| `POSTGRES_PASSWORD` | Database password for the `db` service (required by Compose) |
| `DATABASE_URL` | Local connection used by the API and CLIs (Compose uses `DATABASE_URL_DOCKER`) |
| `APP_ENV` | Environment; `production` or `prod` disables `/docs` and SSE |
| `GEMINI_API_KEY` | Enables AI analysis and term expansion; optional |

The full list is in [.env.example](./.env.example); environment-specific notes are in [AGENTS.md](./AGENTS.md#environment-variables).

## CLI (power user)

Ingestion and analysis also run outside the API, for custom pipelines:

```bash
jobscouter-ingest --source all --limit 20
jobscouter-analyze --limit 20
```

Full commands in [AGENTS.md](./AGENTS.md#cli-tools) and the status flow (`pending → ready_for_ai | discarded → analyzed`) in [AGENTS.md](./AGENTS.md#job-status-flow).

## Roadmap

- Multi-niche: expand beyond technology jobs.
- New sources: onboarding additional providers with `BaseScraper`.
- Matching AI: compare resumes and jobs.
- Product maturity: observability, frontend tests, and automated deploys.

## Contributing

Contributions to code, documentation, design, product, and tests are welcome, in English or Portuguese. Start with the [good first issues](https://github.com/mhenrique94/jobscouter/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22), read [CONTRIBUTING.md](./CONTRIBUTING.md), ask questions in [GitHub Discussions](https://github.com/mhenrique94/jobscouter/discussions), and follow the [Code of Conduct](./CODE_OF_CONDUCT.md). For vulnerabilities, use [SECURITY.md](./SECURITY.md) and do not open a public issue.

The daily [automated follow-up routine](./CONTRIBUTING.md#automated-follow-up-routine) for stale PRs and assigned issues documents deadlines, resets, and exceptions.

## License

This project is licensed under the MIT License. See [LICENSE](./LICENSE).
