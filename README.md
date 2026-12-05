# JobScouter

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Node LTS](https://img.shields.io/badge/Node-LTS-339933?logo=node.js&logoColor=white)](https://nodejs.org/)
[![Next.js 15](https://img.shields.io/badge/Next.js-15-000000?logo=next.js)](https://nextjs.org/)
[![CI](https://img.shields.io/badge/CI-GitHub_Actions-2088FF?logo=githubactions&logoColor=white)](./.github/workflows/tests.yml)
[![License MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](./LICENSE)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](./CONTRIBUTING.md)
[![Good First Issues](https://img.shields.io/github/issues/mhenrique94/jobscouter/good%20first%20issue?label=good%20first%20issues)](https://github.com/mhenrique94/jobscouter/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22)
[![Code of Conduct](https://img.shields.io/badge/Code%20of%20Conduct-Contributor%20Covenant%202.1-4baaaa.svg)](./CODE_OF_CONDUCT.md)
[![Security Policy](https://img.shields.io/badge/Security-Policy-blue.svg)](./SECURITY.md)


## Visao Geral

O JobScouter resolve um problema pratico: buscar vagas em multiplas fontes, reduzir ruido de dados e transformar volume em decisao.

Em vez de apenas baixar anuncios, o sistema:

- centraliza a coleta de vagas;
- aplica filtros de negocio para remover ruido cedo;
- enriquece o resultado com analise de compatibilidade por IA;
- disponibiliza dados estruturados via API e dashboard web.

> Status: projeto em evolucao (pre-1.0). A API e o schema podem mudar; feedback e bem-vindo.

## Para quem e

O JobScouter e para quem procura vagas em tecnologia e quer menos ruido na triagem: desenvolvedores, designers, pessoas de produto, dados, QA, suporte e areas adjacentes. Nao e limitado a esses perfis.

O projeto tambem foi pensado para quem usa um assistente de codigo no dia a dia. Com um agente, da para clonar, configurar e rodar o projeto sem ser especialista em infraestrutura. O mesmo agente ajuda a entender o codigo, rodar testes e preparar uma contribuicao.

Se voce so quer usar, comeca pelo Quick Start. Se quer contribuir, veja [CONTRIBUTING.md](./CONTRIBUTING.md) e as [good first issues](https://github.com/mhenrique94/jobscouter/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22).

## Arquitetura do Ecossistema

Jornada do dado de ponta a ponta:

```text
Ingestao (Legacy Core)
  -> coleta e deduplica vagas por fonte/URL

Analise (Legacy Core)
  -> aplica filtros estaticos e, quando elegivel, score por IA

API Service (FastAPI)
  -> expoe consulta e gatilhos de sincronizacao de forma estruturada

Dashboard (Next.js)
  -> interface para visualizar e gerenciar oportunidades
```

Componentes principais:

- `BaseScraper`: contrato comum para novas fontes.
- `RemoteOKScraper` e `RemotarScraper`: conectores de ingestao.
- `JobIngestionService`: persistencia idempotente.
- `JobFilterService`: filtros estaticos por palavras-chave.
- `ProfileEnricher`: expande os `search_terms` configurados via Gemini antes da busca.
- `AIAnalyzerService`: compatibilidade por Gemini.

### Expansao de termos de busca

Antes de iniciar a ingestao, os `search_terms` do `FilterConfig` sao expandidos automaticamente via Gemini:

- **Frameworks/bibliotecas**: adiciona alternativas do mesmo tipo (ex: `Django` → `Flask`, `FastAPI`).
- **Linguagens**: adiciona os principais frameworks associados (ex: `Python` → `Django`, `Flask`, `FastAPI`).
- **Conceitos genericos** (`fullstack`, `backend`, etc.): sem expansao.

O scraper e chamado uma vez por termo efetivo (originais + adicionados pela IA). A validacao de assertividade continua usando `filter_config.include_keywords` diretamente — nao os termos de busca expandidos.

Sem `GEMINI_API_KEY`, ou em caso de falha na chamada, o sistema usa os termos originais sem interrupcao.

## Quick Start

### Modo recomendado (Deploy unificado com Docker Compose + NGINX)

```bash
cp .env.example .env
docker compose up -d --build
```

Servicos disponiveis apos subir:

- Entrada unica (NGINX): `http://localhost`
- Frontend via proxy: `http://localhost/`
- API via proxy: `http://localhost/api/v1`
- Swagger via proxy: `http://localhost/docs`

### Alternativas rapidas

Modo local (sem stack completa de containers):

```bash
make run-back   # apenas backend (inclui bootstrap + API)
make run-front  # apenas frontend
make run-dev    # backend + frontend locais (db via compose)
make down       # derruba os servicos do compose
```

Operacoes uteis no modo containerizado:

```bash
docker compose logs -f
docker compose down
```

### Com um assistente de codigo

Se voce usa Claude Code, Cursor, Copilot, Codex, Qwen ou similar, pode delegar o setup e a navegacao inicial. Um bom prompt:

```text
Leia README.md, CONTRIBUTING.md e AGENTS.md.
Me ajude a rodar o JobScouter localmente.
Antes de executar, confirme as variaveis do .env, especialmente POSTGRES_PASSWORD.
Nao commite .env nem a pasta docs/.
No final, valide http://localhost/ e http://localhost/api/v1/jobs e me diga o que falhou.
```

O `AGENTS.md` tem o mapa tecnico e as convencoes que o agente deve seguir. O [CONTRIBUTING.md](./CONTRIBUTING.md) tem o fluxo completo para contribuir.

## Configuracao de Ambiente

O projeto usa `.env` na raiz (backend e frontend).

Variaveis essenciais:

| Variavel | Obrigatoria | Default | Uso |
| --- | --- | --- | --- |
| `APP_ENV` | Nao | `development` | Ambiente de execucao; em `production` a API desabilita `/docs` e `/openapi.json` |
| `DATABASE_URL` | Sim | `postgresql+psycopg://postgres:postgres@localhost:5432/jobscouter` | Persistencia da API/CLI |
| `LOG_LEVEL` | Nao | `INFO` | Nivel de log |
| `TZ` | Nao | `America/Sao_Paulo` | Fuso horario dos logs e do painel SSE (aplicado no Compose) |
| `REQUEST_TIMEOUT` | Nao | `20` | Timeout de requisicao HTTP |
| `REMOTEOK_API_URL` | Nao | `https://remoteok.com/api` | Fonte RemoteOK |
| `REMOTAR_BASE_URL` | Nao | `https://remotar.com.br` | Fonte Remotar |
| `REMOTAR_API_URL` | Nao | `https://api.remotar.com.br` | Fonte Remotar |
| `GEMINI_API_KEY` | Sim (analise IA e expansao de termos) | - | Chave Gemini; sem ela, analise IA e expansao de termos sao desativadas |
| `GEMINI_MODEL` | Nao | `models/gemini-2.5-flash-lite` | Modelo preferencial; deve ser da familia `gemini-2.5-flash-lite` ou `gemini-2.5-flash` — modelos fora dessa allowlist sao ignorados com aviso no log |
| `GEMINI_RETRY_DELAY_SECONDS` | Nao | `1.5` | Retry em rate limit |
| `DATABASE_URL_DOCKER` | Nao | `postgresql+psycopg://postgres:postgres@db:5432/jobscouter` | URL do banco usada no servico backend do Compose |
| `POSTGRES_DB` | Nao | `jobscouter` | Nome do banco no servico db |
| `POSTGRES_USER` | Nao | `postgres` | Usuario do banco no servico db |
| `POSTGRES_PASSWORD` | Sim | - | Senha do banco no servico db (defina valor forte) |
| `NEXT_PUBLIC_API_BASE_PATH` | Nao | `/api/v1` | Base relativa da API no frontend |
| `NEXT_PUBLIC_API_BASE_URL` | Nao | vazio | URL do backend para rewrite no modo local sem NGINX |

Observacao: para ambiente de producao, defina `APP_ENV=production` para desabilitar publicamente os endpoints de documentacao da API (`/docs`, `/openapi.json` e `/redoc`).
Observacao: no build do backend via Compose, `APP_ENV=production` instala o pacote em modo nao-editavel; em outros ambientes, usa install editavel para favorecer hot reload de desenvolvimento.
Observacao: para frontend em modo dev no container (`next dev`), alterar `NEXT_PUBLIC_*` exige reiniciar o container frontend para recarregar o ambiente. Em fluxo de build/producao (`next build`), essas variaveis sao build-time e exigem rebuild da imagem.
Observacao: fora do Compose, o fuso horario dos logs depende da variavel `TZ` do ambiente do processo.

## Legado Funcional (Power User)

Embora o JobScouter ofereca experiencia completa via API + Dashboard, os modulos de ingestao e analise podem rodar de forma independente para pipelines customizados.

### CLI de ingestao

```bash
jobscouter-ingest --source all --limit 20
jobscouter-ingest --source remoteok --keyword django --limit 10
```

### CLI de analise

```bash
jobscouter-analyze --limit 20
```

Regras de status utilizadas no fluxo:

- `pending`: sem match de include/exclude.
- `ready_for_ai`: passou no filtro e segue para IA.
- `discarded`: vetada por palavra excluida.
- `analyzed`: analise concluida.

## API Service

Endpoints principais:

- `GET /api/v1/jobs`
- `POST /api/v1/control/sync/ingest`
- `POST /api/v1/control/sync/analyze`
- `GET /api/v1/config`
- `PATCH /api/v1/config`

### Streaming de atividade em tempo real (SSE)

`GET /api/v1/control/stream` — disponivel apenas em `APP_ENV=development`.

Abre uma conexao Server-Sent Events que emite dois tipos de evento:

- `log`: nova linha do arquivo de log da aplicacao (com redaction automatico de segredos).
- `tasks`: snapshot do estado atual das tasks em background (`ingest`, `analyze`, `cleanup`).

```bash
curl -N http://localhost/api/v1/control/stream
```

O endpoint retorna 403 em ambiente de producao.

### Listagem de vagas com paginacao

Query params suportados em `GET /api/v1/jobs`:

- `page` (opcional, default: `1`, minimo: `1`)
- `size` (opcional, default: `50`, minimo: `1`, maximo: `100`)
- `status` (opcional: `pending`, `ready_for_ai`, `discarded`, `analyzed`)
- `min_score` (opcional)

Exemplo de requisicao:

```bash
curl "http://127.0.0.1:8000/api/v1/jobs?page=2&size=20&status=analyzed&min_score=1"
```

Exemplo de resposta:

```json
{
  "items": [
    {
      "id": 101,
      "title": "Python Developer",
      "company": "Acme",
      "url": "https://example.com/jobs/101",
      "description_raw": "...",
      "status": "analyzed",
      "ai_score": 8,
      "ai_summary": "Boa aderencia para backend Python.",
      "ai_analysis_at": "2026-03-28T18:20:31Z"
    }
  ],
  "total": 240,
  "page": 2,
  "size": 20
}
```

## Frontend Web

O dashboard inclui um **painel de atividade** fixo no rodape que consome o endpoint SSE `/control/stream` em tempo real: exibe logs da API e o status das tasks em execucao (`ingest`, `analyze`, `cleanup`). O painel e uma ferramenta de desenvolvimento: o endpoint SSE responde 403 quando a API roda com `APP_ENV=production`, entao o painel permanece offline nesse ambiente.

Detalhes de desenvolvimento do dashboard Next.js (variaveis, scripts e comportamento de paginacao por URL) estao em [web/README.md](./web/README.md).

## Qualidade

```bash
make lint        # Ruff com --fix e format (backend)
make lint-check  # Ruff sem alterar arquivos (CI)
make test        # pytest (backend)
make lint-front  # ESLint (frontend)
make test-front  # placeholder atual do frontend
make check       # lint-check + test + lint-front + test-front
```

Obs.: no estado atual, `make test-front` roda um placeholder definido em `web/package.json`. Testes de frontend estao nas issues de `help wanted`.

## Roadmap e Extensibilidade

- Multi-nicho: estrutura pronta para expansao alem de vagas de tech.
- Novas fontes: onboarding de provedores adicionais com `BaseScraper`.
- IA de matching: evoluir para comparacao curriculo vs vaga.
- Maturidade de produto: ampliar observabilidade, testes frontend e deploy automatizado.

## Contribuicao

O JobScouter e aberto a contribuicoes de codigo, documentacao, design, produto e testes. Voce nao precisa ser especialista para comecar.

Contribuicoes em portugues ou ingles sao bem-vindas. / Contributions in Portuguese or English are welcome.

- Comece pelas [good first issues](https://github.com/mhenrique94/jobscouter/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22).
- Leia o [CONTRIBUTING.md](./CONTRIBUTING.md) para setup, padroes e fluxo de PR.
- Siga o [Codigo de Conduta](./CODE_OF_CONDUCT.md).
- Para vulnerabilidades, siga o [SECURITY.md](./SECURITY.md) e nao abra issue publica.
- Duvidas, ideias e "como eu faco X?": [GitHub Discussions](https://github.com/mhenrique94/jobscouter/discussions).

Ao abrir contribuicoes, use os templates:

- Issue de bug: [Bug Report](./.github/ISSUE_TEMPLATE/bug_report.md)
- Issue de feature: [Feature Request](./.github/ISSUE_TEMPLATE/feature_request.md)
- Nova fonte de vagas: [Nova fonte](./.github/ISSUE_TEMPLATE/new_job_source.md)
- Tarefa para contribuidor: [Tarefa para contribuidor](./.github/ISSUE_TEMPLATE/task.md)
- Pull request: [PR Template](./.github/pull_request_template.md)

## Licenca

Este projeto esta sob a licenca MIT. Veja [LICENSE](./LICENSE).
