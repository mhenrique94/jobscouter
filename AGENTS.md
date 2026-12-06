# AGENTS.md — JobScouter

## Visão Geral

**JobScouter** é um sistema completo de coleta, filtragem e análise de vagas de emprego com IA.
Arquitetura: `Scrapers → Ingestion → Filtros → IA (Gemini) → API → Dashboard (Next.js)`.

## Tech Stack

- **Backend**: Python 3.11+, FastAPI, SQLModel (SQLAlchemy 2.0), Alembic, Ruff, pytest + pytest-asyncio
- **Frontend**: Next.js 15 (App Router), React 19, TypeScript (strict), Tailwind CSS 4, shadcn + lucide-react
- **Database**: PostgreSQL 16
- **Proxy**: NGINX 1.27 (roteamento unificado frontend + API + docs)

## Dev Commands

```bash
# Full stack (recomendado)
cp .env.example .env  # edite credenciais
docker compose up -d --build

# Backend only
make install     # instala deps (bootstrap.sh --install-only)
make prepare     # setup completo do backend (venv + db + migrations)
make run-back    # bootstrap + API (uvicorn em :8000)

# Frontend only
make install-front
make prepare-front
make run-front   # Next.js dev server

# Local dev (backend + frontend, db via compose)
make run-dev

# Down
make down        # docker compose down
```

### Qualidade de Código

```bash
make lint        # ruff check --fix + format (src, tests)
make lint-check  # ruff check + format --check, sem alterar arquivos (CI)
make test        # pytest (use ARGS='caminho' para testes específicos)
make lint-front  # eslint (frontend)
make test-front  # placeholder atual: testes frontend ainda não configurados
make check       # lint-check + test + lint-front + test-front
```

### Logs e Acesso a Containers

```bash
make logs       # todos os logs do compose
make logs-back  # logs do backend
make logs-front # logs do frontend
make logs-nginx # logs do nginx
make sh-back    # shell no backend
make sh-front   # shell no frontend
make sh-db      # shell no banco
```

## CLI Tools

```bash
# Ingestão
jobscouter-ingest --source all --limit 20
jobscouter-ingest --source remoteok --keyword django --limit 10
jobscouter-ingest --continuous  # modo recorrente com controle de ciclos

# Análise
jobscouter-analyze --limit 20
```

## Source Structure

- `src/jobscouter/` — Python package root
  - `api/` — FastAPI app (`main.py`), dependências DI (`deps.py`), rotas (`routes/`)
  - `core/` — Configuração, logging, utilitários
  - `db/` — Modelos SQLModel e sessões
  - `scrapers/` — BaseScraper, RemoteOKScraper, RemotarScraper
  - `services/` — JobIngestionService, JobFilterService, AIAnalyzerService, ProfileEnricher
  - `schemas/` — Schemas Pydantic
  - `main.py` — CLI de ingestão (entry point: `jobscouter-ingest`)
  - `analyze_main.py` — CLI de análise (entry point: `jobscouter-analyze`)
- `web/` — Next.js frontend (App Router, src/structure)
- `alembic/` — Migrações do banco
- `tests/` — Testes do backend (pytest)
- `filters.yaml` — Configuração de filtros (keywords include/exclude)
- `docs/` — Artefatos locais de planejamento (não versionados; não commitar)

## API Endpoints

| Método | Path | Descrição |
|---|---|---|
| `GET` | `/api/v1/jobs` | Listagem com paginação (`page`, `size`, `status`, `min_score`) |
| `POST` | `/api/v1/control/sync/ingest` | Trigger de ingestão |
| `POST` | `/api/v1/control/sync/analyze` | Trigger de análise |
| `GET` | `/api/v1/config` | Obter config de filtros |
| `PATCH` | `/api/v1/config` | Atualizar config de filtros |
| `GET` | `/api/v1/health` | Retorna o status de saúde da API e a versão da aplicação |

**Serviços expostos (deploy Docker):**
- Dashboard: `http://localhost/`
- API: `http://localhost/api/v1`
- Swagger Docs: `http://localhost/docs` (desabilitado em `APP_ENV=production`)

## Environment Variables

- `.env` na raiz (nunca commitar — usar `.env.example`)
- **Obrigatória no compose**: `POSTGRES_PASSWORD` (o compose falha sem ela)
- **Opcional**: `GEMINI_API_KEY` (sem ela, análise IA e expansão de termos são desativadas)
- **Importantes**: `DATABASE_URL` (local), `DATABASE_URL_DOCKER` (compose), `APP_ENV`, `NEXT_PUBLIC_API_BASE_PATH`
- Ver `.env.example` para lista completa com defaults

## Job Status Flow

```
pending → ready_for_ai | discarded → analyzed
```

- `pending` — sem match de include/exclude
- `ready_for_ai` — passou no filtro estático, aguarda IA
- `discarded` — vetada por palavra excluída
- `analyzed` — análise IA concluída (com score Gemini)

## Important Quirks

- **pytest**: `pythonpath = ["src"]` em pyproject.toml — imports são `jobscouter.*`, nunca `src.jobscouter.*`
- **Ruff**: line-length = 100, alvos `src` e `tests`
- **`APP_ENV=production`**: desabilita `/docs`, instala pacotes non-editable
- **`make test-front`**: executa o placeholder atual do frontend; testes ainda não configurados
- **Backend entrypoint**: `jobscouter.api.main:app`
- **Frontend env vars**: `NEXT_PUBLIC_*` são build-time; mudança exige rebuild
- **Docker Compose**: container names são `jobscouter-backend`, `jobscouter-frontend`, `jobscouter-db`, `jobscouter-nginx`
- **NGINX**: proxy reverso unifica tudo em `localhost` (frontend raiz, API em `/api/v1`, docs em `/docs`)

## Commit Style

Conventional Commits: `type(scope): description`

Tipos: `feat`, `fix`, `docs`, `refactor`, `test`, `chore`

### Branch Naming

```
feat/nome-curto-da-mudanca
fix/descricao-curta-do-bug
docs/ajuste-documentacao
```

## Fluxo de Contribuição

1. Leia `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md` e `SECURITY.md` antes de abrir uma issue ou PR.
2. Para mudanças de código, crie uma branch a partir de `main` e mantenha o escopo pequeno.
3. Prefira issues com o label `good first issue` para a primeira contribuição.
4. Para uma nova fonte de vagas, siga o passo a passo em `CONTRIBUTING.md` e abra a issue com o template **Nova fonte de vagas**.
5. Abra o PR usando `.github/pull_request_template.md` e vincule a issue (`Closes #N`).
6. Aguarde o CI (backend + frontend) e a revisão de um mantenedor.
7. Dúvidas e ideias: use GitHub Discussions.

### Definition of Done

- [ ] O comportamento novo ou alterado tem teste (ou justificativa explícita no PR).
- [ ] `make lint-check` e `make test` passam; `make lint-front` passa quando houver mudança no frontend.
- [ ] Nenhum segredo, `.env` ou artefato de `docs/` foi commitado.
- [ ] README/CONTRIBUTING atualizados quando o comportamento público mudar.

## Branch Protection

`main` protegida via GitHub Rulesets:
- Push direto bloqueado; toda mudança entra por PR.
- 1 aprovação obrigatória para contribuidores externos.
- Aprovações são descartadas a cada push; o último push precisa de aprovação.
- Checks obrigatórios: `Backend (pytest)` e `Frontend (npm test)`.
- A branch precisa estar atualizada com a `main` antes do merge.
- Threads de revisão precisam ser resolvidas.
- Mantenedores com role admin têm bypass apenas para merge de PR (nunca para push direto).
- Force push e deleção da `main` bloqueados.

## Regras de Comunidade

- `CODE_OF_CONDUCT.md`: Contributor Covenant 2.1; relatos de conduta pelo canal privado do repositório.
- `SECURITY.md`: vulnerabilidades nunca em issue pública; use GitHub Security Advisories.
- `CONTRIBUTING.md`: setup, padrões, fluxo de PR e guia de nova fonte de vagas.
- Issues e PRs usam templates em `.github/`; não commitar `.env` nem artefatos de `docs/`.

## Pontos de Atenção

1. **Segredos**: nunca commitar `.env`. Usar `.env.example` com placeholders.
2. **Tests frontend**: `make test-front` pode ser placeholder — verificar `web/Makefile`.
3. **Filtros**: `filters.yaml` controla termos de busca e keywords de exclusão/inclusão.
4. **Modo contínuo**: `jobscouter-ingest --continuous` para ingestão recorrente.
5. **Produção**: `APP_ENV=production` desabilita docs e instala pacotes non-editable.
