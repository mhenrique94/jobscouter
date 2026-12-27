<!-- Mantenha este documento em sincronia com CONTRIBUTING.md. -->

# Contribuindo com o JobScouter

[English](CONTRIBUTING.md) | **Português (pt-BR)**

Obrigado por considerar contribuir com o JobScouter. Este é um projeto open source para buscar vagas em tecnologia, reduzir ruído e transformar volume em decisão — e ele fica melhor com gente de fora.

Você não precisa ser especialista para começar. O projeto foi pensado para ser inicializado e usado com a ajuda de um assistente de código (Claude Code, Cursor, Copilot, Codex, Qwen etc.), então use o agente como companheiro: ele ajuda a entender o código, rodar comandos e escrever testes. Você traz o contexto, a curiosidade e a decisão.

## Para quem é

- Desenvolvedores, designers, pessoas de produto, dados, QA, suporte e áreas adjacentes de tecnologia.
- Pessoas que estão aprendendo e querem contribuir em um projeto real com escopo pequeno.
- Pessoas que usam assistentes de código no dia a dia e querem um projeto para praticar.
- Pessoas que só querem usar o JobScouter para procurar vagas e, no caminho, reportar um bug ou sugerir uma melhoria.

## Idioma

Issues, PRs e comentários podem ser escritos em **inglês (en-US)** ou **português (pt-BR)**. Respondemos no idioma em que a pessoa escreveu.

Os templates de issue e PR são bilíngues (EN / pt-BR): preencha no idioma que preferir (ou em ambos). / Issue and PR templates are bilingual (EN / pt-BR): fill them in using the language you prefer (or both).

## Formas de contribuir

| Forma | Como começar |
|---|---|
| Reportar um bug | Abra uma issue com o template **Bug report**. |
| Sugerir uma melhoria | Abra uma issue com o template **Feature request**. |
| Propor uma nova fonte de vagas | Abra uma issue com o template **Nova fonte de vagas**. |
| Propor uma tarefa curada | Abra uma issue com o template **Tarefa para contribuidor**. |
| Implementar uma issue | Procure [`good first issue`](https://github.com/mhenrique94/jobscouter/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22) ou [`help wanted`](https://github.com/mhenrique94/jobscouter/issues?q=is%3Aissue+is%3Aopen+label%3A%22help+wanted%22). |
| Melhorar documentação | Corrija um erro, melhore um guia ou escreva um exemplo. |
| Adicionar testes | Escolha um comportamento sem cobertura e escreva o teste. |
| Revisar PRs | Comente construtivamente em PRs abertos. |
| Divulgar | Compartilhe o projeto com quem procura vagas ou quer contribuir. |

Código não é o único caminho. Issues bem descritas, prints, traduções e feedback de uso valem muito.

## Código de conduta

Ao participar, você concorda com o [Código de Conduta](./CODE_OF_CONDUCT.pt-BR.md). Seja respeitoso, objetivo e colaborativo em issues, PRs, revisões e discussões.

Para relatos de conduta, use o canal privado descrito no próprio código de conduta.

## Antes de começar

1. Leia o [README](./README.pt-BR.md) e este guia.
2. Procure issues existentes antes de abrir uma nova.
3. Para mudanças pequenas (bug, teste, documentação), pode ir direto para o PR.
4. Para mudanças grandes (nova fonte, refatoração, mudança de contrato da API), abra uma issue de proposta antes. Isso evita trabalho duplicado e alinha o escopo.
5. Se for pegar uma issue, siga a seção [Assumindo uma issue](#assumindo-uma-issue).

## Assumindo uma issue

Issue aberta não é issue reservada. Para assumir uma:

1. Comente na issue dizendo que quer trabalhar nela e aguarde a atribuição. Contribuidores externos não conseguem se auto-atribuir; um mantenedor faz a atribuição.
2. A atribuição reserva a issue por **7 dias corridos**; quando houver múltiplos assignees, cada um é avaliado individualmente.
3. Dentro desse prazo, abra um **draft PR** ou comente um progresso concreto (o que já foi feito e qual é o próximo passo).
4. Sem draft PR nem progresso em 7 dias, a rotina automática (ou um mantenedor) remove a atribuição e a issue fica livre para outra pessoa.
5. Se não puder continuar antes disso, avise na issue para liberarmos.

Issues com as labels `good first issue` ou `help wanted` recebem automaticamente um comentário com o checklist ao serem atribuídas.

Enquanto a issue estiver reservada, evite abrir um PR paralelo para a mesma coisa: comente antes para alinhar.

## Rotina automática de acompanhamento

Uma rotina de GitHub Actions roda diariamente às 09:00 (`America/Sao_Paulo`) para manter PRs e issues atribuídas em movimento. Ela só comenta e atualiza labels/assignees; nunca aprova, revisa, mergeia ou fecha issues.

- **PRs aguardando o autor (`waiting-author`)**: após 7 dias sem push nem comentário humano do autor depois de uma review `CHANGES_REQUESTED` ativa, a rotina publica um lembrete bilíngue e adiciona a label. Se ainda não houver atividade do autor 7 dias após esse aviso efetivo (14 dias no fluxo normal), o PR é fechado com comentário bilíngue e `waiting-author` é removida. PR aprovado com a branch atrás da base (`BEHIND`) recebe o lembrete de 7 dias, mas nunca é fechado automaticamente. Qualquer novo push ou comentário do autor zera o ciclo e remove a label.
- **PRs aguardando um mantenedor (`waiting-maintainer`)**: review pendente, re-review após push, pronto para merge ou workflow aguardando aprovação geram lembrete após 2 dias, segundo lembrete 3 dias depois do primeiro (5 dias no fluxo normal) e depois lembretes semanais. Os mantenedores configurados (`MAINTAINERS`) são mencionados, excluindo o autor do PR. Esses PRs nunca são fechados; quando a ação é concluída, a label é removida e os lembretes param.
- **Issues atribuídas (`waiting-assignee`)**: após 5 dias sem progresso, o assignee recebe um aviso bilíngue e a label é adicionada. Se ainda não houver progresso 2 dias após esse aviso efetivo (7 dias no fluxo normal), o assignee é removido com comentário bilíngue; a issue permanece aberta e volta a ficar livre. Comentário humano do assignee após a atribuição ou PR aberto vinculado autorado pelo assignee zera/isenta o relógio. Múltiplos assignees são avaliados individualmente, e a label fica presente enquanto ao menos um assignee estiver em aviso ou suspensão.
- **Issues vinculadas**: quando um PR é fechado por inatividade, issues abertas vinculadas a ele (referências de fechamento) e atribuídas ao autor do PR são liberadas com comentário bilíngue, removendo apenas a atribuição desse autor. A issue permanece aberta; issues com outro PR aberto vinculado ou `do-not-close` são ignoradas.
- **Exceção**: itens com a label `do-not-close` são ignorados completamente, inclusive quando aparecem como issue vinculada de um PR fechado.
- **Suspensão e bots**: comentário de mantenedor humano após o aviso efetivo suspende o fechamento/liberação automáticos naquele ciclo. Comentários, reviews e assignees de bots são ignorados.
- **Prévia manual**: mantenedores podem rodar `workflow_dispatch` com `dry_run=true` (padrão) para ver as ações planejadas sem mutações.

## Setup de desenvolvimento

### Requisitos

- Python 3.11+
- Node.js LTS
- Docker com Docker Compose
- Git

### Opção 1 — Docker Compose (recomendado)

Sobe db + backend + frontend + NGINX em uma única entrada.

```bash
cp .env.example .env
# Edite .env: POSTGRES_PASSWORD é obrigatória no compose.
# GEMINI_API_KEY é opcional; sem ela, a análise por IA fica desativada.
docker compose up -d --build
```

Serviços:

- Dashboard: `http://localhost/`
- API via proxy: `http://localhost/api/v1`
- Swagger: `http://localhost/docs`

Valide:

```bash
curl -i http://localhost/
curl -i http://localhost/api/v1/jobs
```

Encerre com:

```bash
docker compose down
```

### Opção 2 — local, sem a stack completa

Backend:

```bash
make install   # cria .venv e instala dependências
# Na primeira execução, o bootstrap pode criar .env e parar para revisão.
# Edite POSTGRES_PASSWORD e, se quiser IA, GEMINI_API_KEY; rode de novo.
make prepare   # sobe o db via compose e aplica migrações
make run-back  # inicia a API em http://localhost:8000
```

Frontend, em outro terminal:

```bash
make install-front
make run-front  # Next.js em http://localhost:3000
```

Ou os dois de uma vez:

```bash
make run-dev
```

### Setup assistido por agente

Se você usa um assistente de código, cole um prompt como este:

```text
Você está no repositório JobScouter (Python/FastAPI + Next.js).

Leia README.pt-BR.md, CONTRIBUTING.pt-BR.md e AGENTS.pt-BR.md antes de agir.
Não commite .env nem a pasta docs/.

Meu objetivo é: <descreva a contribuição em uma frase>.

Antes de editar:
1. confirme que a main está atualizada;
2. encontre os arquivos e testes relacionados;
3. proponha um plano curto.

Depois:
4. implemente a menor mudança que resolve o problema;
5. adicione ou ajuste testes;
6. rode make lint-check e make test; se mexer no frontend, rode make lint-front;
7. mostre o diff e um resumo do que foi validado.

Se algo estiver ambíguo, pergunte antes de implementar.
```

O `AGENTS.pt-BR.md` (espelho de `AGENTS.md`) tem o mapa técnico, comandos e convenções que o agente deve seguir.

## Mapa do projeto

Fluxo de dados:

```text
Scrapers → Ingestão idempotente → Filtros estáticos → Análise por IA → API FastAPI → Dashboard Next.js
```

Estrutura principal:

```text
src/jobscouter/
├── api/            # App FastAPI, dependências e rotas
│   ├── main.py
│   └── routes/     # jobs, config, control
├── core/           # Configuração e logging
├── db/             # Modelos SQLModel e sessões
├── scrapers/       # BaseScraper, RemoteOK, Remotar
├── services/       # Ingestão, filtros, análise IA, enriquecimento
├── schemas/        # Schemas Pydantic
├── main.py         # CLI de ingestão (jobscouter-ingest)
└── analyze_main.py # CLI de análise (jobscouter-analyze)

web/src/
├── app/            # Páginas Next.js (App Router)
├── components/     # Componentes do dashboard
└── lib/api.ts      # Cliente da API

alembic/            # Migrações do banco
tests/              # Testes do backend (pytest)
```

Onde mexer:

- Contrato da API: `src/jobscouter/api/routes/` e `src/jobscouter/schemas/`.
- Regras de filtro: `src/jobscouter/services/filter.py` e `filters.yaml`.
- Ingestão e deduplicação: `src/jobscouter/services/ingestion.py`.
- Nova fonte de vagas: `src/jobscouter/scrapers/`.
- Análise por IA: `src/jobscouter/services/analyzer.py`.
- Dashboard: `web/src/`.
- Migrações: `alembic/versions/`.

## Fluxo de contribuição

1. Faça um fork (ou use uma branch no repositório, se tiver permissão).
2. Atualize a `main` e crie uma branch:

   ```bash
   git switch main
   git pull --ff-only
   git switch -c feat/nome-curto
   ```

3. Implemente a mudança com o menor escopo possível.
4. Rode as validações locais.
5. Faça commits pequenos e com mensagem clara.
6. Abra o PR usando o template e vincule a issue (`Closes #N`).
7. Acompanhe o CI e responda aos comentários de revisão.
8. Após o merge, apague a branch (se ainda existir).

## Padrões de código

### Python

- Python 3.11+, FastAPI, SQLModel (SQLAlchemy 2.0).
- Linter e formatter: **Ruff**, `line-length = 100`.
- Testes: **pytest** com **pytest-asyncio** (`asyncio_mode = auto`).
- Imports da aplicação são `jobscouter.*` (o `pythonpath` aponta para `src`); scripts operacionais em `scripts/` são importados diretamente (ex.: `community_followup`), com `scripts` também no `pythonpath`.
- Prefira mudanças pequenas e nomes explícitos.
- Não altere comportamento não relacionado no mesmo PR.

### Frontend

- Next.js 15 (App Router), React 19, TypeScript strict, Tailwind CSS 4.
- Componentes no estilo shadcn + `lucide-react`.
- ESLint com `eslint-config-next`.
- Testes de frontend ainda não estão configurados; há uma issue de `help wanted` para isso. Se você for adicionar testes, combine antes para não duplicar setup.

### Comandos de qualidade

```bash
make lint        # Ruff com --fix e format (backend)
make lint-check  # Ruff sem alterar arquivos (ideal para CI)
make test        # pytest (backend)
make lint-front  # ESLint (frontend)
make test-front  # placeholder atual do frontend
make check       # lint-check + test + lint-front + test-front
```

Para rodar um teste específico:

```bash
make test ARGS='tests/unit/test_jobs_route.py::test_list_jobs_returns_paginated_response'
```

Se o `make` reclamar que o ambiente virtual não existe, rode `make install` primeiro.

### Commits

O projeto adota [Conventional Commits](https://www.conventionalcommits.org/):

```text
type(scope): descrição curta
```

Tipos comuns:

| Tipo | Uso |
|---|---|
| `feat` | Nova funcionalidade |
| `fix` | Correção de bug |
| `docs` | Documentação |
| `refactor` | Refatoração sem mudança de comportamento |
| `test` | Testes |
| `chore` | Manutenção, tooling, dependências |
| `ci` | CI/CD |

Exemplos:

```text
feat(api): adiciona filtro por fonte
fix(scraper): corrige fallback da busca na Remotar
docs(readme): reorganiza quick start
test(filter): cobre keywords com acento
```

Prefira mensagens curtas e no imperativo. Um commit por mudança lógica.

### Branches

```text
feat/nome-curto-da-mudanca
fix/descricao-curta-do-bug
docs/ajuste-documentacao
test/cobertura-do-filtro
```

## Adicionando uma nova fonte de vagas

Novas fontes são uma das contribuições mais valiosas. O contrato é pequeno:

1. Abra uma issue com o template **Nova fonte de vagas** para alinhar antes.
2. Crie `src/jobscouter/scrapers/<fonte>.py` herdando de `BaseScraper`.
3. Implemente `fetch_jobs(...)` e normalize cada vaga para `JobPayload`.
4. Registre a fonte nos dois lugares:
   - `src/jobscouter/main.py` (CLI: dicionário `scrapers`, `--source` e `source_labels`);
   - `src/jobscouter/api/routes/control.py` (API: dicionário `scrapers` e tipo `Literal` do parâmetro `source`).
5. Se a fonte tiver URL configurável, adicione a variável em `src/jobscouter/core/config.py` e `.env.example`.
6. Escreva testes com `httpx.MockTransport` (veja `tests/unit/test_remotar_scraper.py`).
7. Atualize `README.md` e `README.pt-BR.md` com a nova fonte.

Esqueleto mínimo:

```python
from __future__ import annotations

from datetime import datetime

from jobscouter.schemas.job import JobPayload
from jobscouter.scrapers.base import BaseScraper


class MinhaFonteScraper(BaseScraper):
    source_name = "minha-fonte"

    async def fetch_jobs(
        self,
        limit: int | None = None,
        max_pages: int | None = None,
        keyword: str | None = None,
        checkpoint_date: datetime | None = None,
    ) -> list[JobPayload]:
        _ = max_pages
        payload = await self._get_json("https://api.exemplo.com/jobs")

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

Se a fonte tiver data de publicação, mapeie para `created_at`; caso contrário, o default é o horário da coleta.

Checklist de aceite para uma nova fonte:

- [ ] A fonte foi registrada na CLI e na API.
- [ ] Campos obrigatórios (`title`, `company`, `url`, `source`) são validados.
- [ ] Vagas sem dados mínimos são ignoradas com log, sem quebrar o ciclo.
- [ ] Há teste cobrindo resposta normal, resposta vazia e erro HTTP.
- [ ] A variável de ambiente (se houver) está documentada.
- [ ] `README.md` e `README.pt-BR.md` listam a nova fonte.

## Documentação bilíngue

A documentação pública e de agentes usa **inglês como idioma principal** (`<DOC>.md`) e **português (pt-BR) como secundário** (`<DOC>.pt-BR.md`) no mesmo diretório:

- Mantenha o comentário HTML de sincronia na linha 1 (`<!-- Keep this document in sync with <DOC>.pt-BR.md. -->` / `<!-- Mantenha este documento em sincronia com <DOC>.md. -->`).
- Mantenha o switch de idioma logo abaixo do título `#` (`**English** | [Português (pt-BR)](<DOC>.pt-BR.md)` / `[English](<DOC>.md) | **Português (pt-BR)**`).
- Links entre documentos devem permanecer no mesmo idioma (`CONTRIBUTING.md` aponta para `CODE_OF_CONDUCT.md`; `CONTRIBUTING.pt-BR.md` aponta para `CODE_OF_CONDUCT.pt-BR.md`).
- Sempre que atualizar um documento bilíngue ou alterar comportamento público, atualize `<DOC>.md` e `<DOC>.pt-BR.md` juntos.

## Pull requests

Use o template bilíngue em [`.github/pull_request_template.md`](./.github/pull_request_template.md) (preencha em português, inglês ou ambos). Um bom PR tem:

- contexto do problema e link da issue;
- o que mudou e por quê;
- como validar (comandos e passos);
- evidências visuais quando mexer no dashboard;
- riscos, impactos e breaking changes;
- checklist de testes e documentação.

Boas práticas:

- Se a mudança alterar comportamento público ou docs cobertos pelo padrão, atualize `<DOC>.md` e `<DOC>.pt-BR.md` juntos (por exemplo, `README.md` e `README.pt-BR.md`).
- Mantenha o PR pequeno e com um objetivo.
- Draft PR é bem-vindo para feedback inicial.
- Não faça force push em uma branch com revisão em andamento sem avisar.
- Se o CI falhar, corrija antes de pedir revisão.
- Se não souber como resolver um comentário, pergunte.

O CI roda:

- `Backend (pytest)` — testes do backend;
- `Frontend (npm test)` — placeholder atual do frontend;
- lint de backend e frontend (Ruff + ESLint).

A `main` exige PR, 1 aprovação para contribuidores externos e os checks acima. Além disso:

- aprovações são descartadas quando novos commits são enviados;
- o último push precisa ser aprovado por outra pessoa;
- a branch precisa estar atualizada com a `main` antes do merge;
- todas as conversas de revisão precisam ser resolvidas.

Mantenedores com role admin têm bypass apenas para merge de PR, nunca para push direto.

## Segurança de segredos

- Nunca commite `.env`.
- Em `.env.example`, use apenas placeholders (`CHANGE_ME_*`).
- Evite defaults sensíveis no `docker-compose.yml`.
- Ao colar logs em issues/PRs, remova DSNs, chaves, tokens e headers de autorização.
- Se um segredo for exposto, avise os mantenedores imediatamente para rotação. Veja [SECURITY.pt-BR.md](./SECURITY.pt-BR.md).

Checklist rápido antes do PR:

```bash
git diff -- .env .env.example docker-compose.yml
docker compose config
```

Se aparecer qualquer valor real de credencial no diff, remova antes do push.

## Dúvidas e ideias

- Use [GitHub Discussions](https://github.com/mhenrique94/jobscouter/discussions) para perguntas, ideias e “como eu faço X?”.
- Para bugs e propostas, use as issues com o template adequado.
- Para segurança, use o canal privado descrito em [SECURITY.pt-BR.md](./SECURITY.pt-BR.md).

Obrigado por contribuir. Cada issue bem descrita, teste ou correção de documentação ajuda o projeto a crescer.
