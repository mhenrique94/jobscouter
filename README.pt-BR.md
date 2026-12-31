<!-- Mantenha este documento em sincronia com README.md. -->

# JobScouter

[English](README.md) | **Português (pt-BR)**

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Node LTS](https://img.shields.io/badge/Node-LTS-339933?logo=node.js&logoColor=white)](https://nodejs.org/)
[![Next.js 15](https://img.shields.io/badge/Next.js-15-000000?logo=next.js)](https://nextjs.org/)
[![CI](https://img.shields.io/badge/CI-GitHub_Actions-2088FF?logo=githubactions&logoColor=white)](./.github/workflows/tests.yml)
[![License MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](./LICENSE)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](./CONTRIBUTING.pt-BR.md)
[![Good First Issues](https://img.shields.io/github/issues/mhenrique94/jobscouter/good%20first%20issue?label=good%20first%20issues)](https://github.com/mhenrique94/jobscouter/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22)
[![Code of Conduct](https://img.shields.io/badge/Code%20of%20Conduct-Contributor%20Covenant%202.1-4baaaa.svg)](./CODE_OF_CONDUCT.pt-BR.md)
[![Security Policy](https://img.shields.io/badge/Security-Policy-blue.svg)](./SECURITY.pt-BR.md)

## Visão geral

O JobScouter resolve um problema prático: buscar vagas em várias fontes, reduzir o ruído dos dados e transformar volume em decisão.

Em vez de apenas baixar anúncios soltos, ele entrega uma lista estruturada, filtrada e pontuada por IA.

- **Coleta**: scrapers plugáveis para cada fonte de vagas.
- **Filtros**: regras de include/exclude aplicadas antes da análise cara.
- **IA**: compatibilidade estimada por Gemini, com resumo por vaga.
- **API e dashboard**: FastAPI e Next.js para consultar e acompanhar tudo.

> Status: projeto em evolução (pré-1.0). A API e o schema podem mudar; feedback é bem-vindo.

## Para quem é

Para quem procura vagas em tecnologia e quer menos ruído na triagem — desenvolvimento, design, produto, dados, QA, suporte e áreas adjacentes. Também foi pensado para quem usa um assistente de código: com um agente, dá para clonar, configurar e rodar o projeto sem ser especialista em infraestrutura, e o mesmo agente ajuda a entender o código, rodar testes e preparar uma contribuição.

## Como funciona

```text
Scrapers → Ingestão → Filtros → IA (Gemini) → API FastAPI → Dashboard Next.js
```

- `BaseScraper` define o contrato das fontes; `RemoteOKScraper` e `RemotarScraper` são os conectores atuais.
- `JobIngestionService` persiste as vagas de forma idempotente.
- `JobFilterService` aplica os filtros estáticos de palavras-chave.
- `ProfileEnricher` expande os termos de busca antes da coleta.
- `AIAnalyzerService` calcula a compatibilidade e gera o resumo por vaga.

A expansão de termos usa Gemini para adicionar frameworks e linguagens relacionadas aos `search_terms`; conceitos genéricos como `backend` e `fullstack` não são expandidos. A validação de assertividade continua usando `include_keywords`, e sem `GEMINI_API_KEY` o sistema segue com os termos originais.

Detalhes do mapa do projeto em [CONTRIBUTING.pt-BR.md](./CONTRIBUTING.pt-BR.md#mapa-do-projeto).

## Rodando o projeto

```bash
cp .env.example .env
docker compose up -d --build
```

Antes de subir, substitua o placeholder `CHANGE_ME_STRONG_PASSWORD` de `POSTGRES_PASSWORD` no `.env` e repita a mesma senha em `DATABASE_URL` e `DATABASE_URL_DOCKER`, esta última exigida pelo Compose e já preenchida no `.env.example`.

Para desenvolvimento local:

```bash
make run-dev  # backend + frontend locais (db via compose)
make check    # lint-check + test + lint-front + test-front
```

- Setup detalhado: [CONTRIBUTING.pt-BR.md](./CONTRIBUTING.pt-BR.md#setup-de-desenvolvimento)
- Setup com assistente de código: [CONTRIBUTING.pt-BR.md](./CONTRIBUTING.pt-BR.md#setup-assistido-por-agente)
- Comandos de qualidade: [CONTRIBUTING.pt-BR.md](./CONTRIBUTING.pt-BR.md#comandos-de-qualidade)

## API

| Endpoint | Descrição |
|---|---|
| `GET /api/v1/jobs` | Lista vagas com paginação e filtros |
| `POST /api/v1/control/sync/ingest` | Dispara uma ingestão |
| `POST /api/v1/control/sync/analyze` | Dispara a análise por IA |
| `GET /api/v1/config` | Lê a configuração de filtros |
| `PATCH /api/v1/config` | Atualiza a configuração de filtros |

```bash
curl "http://localhost/api/v1/jobs?page=1&size=20&status=analyzed&min_score=1&source=remoteok"
```

O filtro `source` aceita uma ou mais fontes, sem distinguir maiúsculas de minúsculas. Para combinar fontes, repita o parâmetro:

```bash
curl "http://localhost/api/v1/jobs?source=remoteok&source=remotar"
```

O endpoint `GET /api/v1/control/stream` expõe logs e estado das tasks via SSE para o painel de atividade, mas responde 403 quando `APP_ENV` é `production` ou `prod`. Detalhes em [web/README.pt-BR.md](./web/README.pt-BR.md#streaming-de-atividade-sse).

Contrato completo e teste interativo dos endpoints em [http://localhost/docs](http://localhost/docs).

## Configuração

O projeto usa um `.env` na raiz, criado a partir de [.env.example](./.env.example).

| Variável | Uso |
|---|---|
| `POSTGRES_PASSWORD` | Senha do banco no serviço `db` (obrigatória no Compose) |
| `DATABASE_URL` | Conexão local da API e das CLIs (no Compose, vale `DATABASE_URL_DOCKER`) |
| `APP_ENV` | Ambiente; `production` ou `prod` desabilita `/docs` e o SSE |
| `GEMINI_API_KEY` | Habilita análise por IA e expansão de termos; opcional |

A lista completa está em [.env.example](./.env.example); observações por ambiente em [AGENTS.pt-BR.md](./AGENTS.pt-BR.md#variáveis-de-ambiente).

## CLI (power user)

Ingestão e análise também rodam fora da API, para pipelines customizados:

```bash
jobscouter-ingest --source all --limit 20
jobscouter-analyze --limit 20
```

Comandos completos em [AGENTS.pt-BR.md](./AGENTS.pt-BR.md#ferramentas-cli) e o fluxo de status (`pending → ready_for_ai | discarded → analyzed`) em [AGENTS.pt-BR.md](./AGENTS.pt-BR.md#fluxo-de-status-das-vagas).

## Roadmap

- Multi-nicho: expandir além de vagas de tecnologia.
- Novas fontes: onboarding de provedores adicionais com `BaseScraper`.
- IA de matching: comparar currículo e vaga.
- Maturidade de produto: observabilidade, testes de frontend e deploy automatizado.

## Contribuição

Contribuições de código, documentação, design, produto e testes são bem-vindas, em português ou inglês. Comece pelas [good first issues](https://github.com/mhenrique94/jobscouter/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22), leia o [CONTRIBUTING.pt-BR.md](./CONTRIBUTING.pt-BR.md), tire dúvidas nas [GitHub Discussions](https://github.com/mhenrique94/jobscouter/discussions) e siga o [Código de Conduta](./CODE_OF_CONDUCT.pt-BR.md). Para vulnerabilidades, use o [SECURITY.pt-BR.md](./SECURITY.pt-BR.md) e não abra issue pública.

A [rotina automática de acompanhamento](./CONTRIBUTING.pt-BR.md#rotina-automática-de-acompanhamento) diária para PRs parados e issues atribuídas documenta prazos, resets e exceções.

## Licença

Este projeto está sob a licença MIT. Veja [LICENSE](./LICENSE).
