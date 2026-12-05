---
name: Nova fonte de vagas / New job source
about: Proponha ou implemente um novo scraper para o JobScouter / Propose or implement a new scraper for JobScouter
title: "[FONTE] "
labels: [new-source, enhancement]
assignees: []
---

## Fonte / Source

- Nome / Name:
- Site / Website:
- URL da API ou da listagem / API or listing URL:
- Público-alvo (ex.: vagas remotas globais, Brasil, design, produto) / Target audience (e.g., global remote jobs, Brazil, design, product):

## Acesso / Access

- [ ] API pública / Public API
- [ ] HTML público / Public HTML
- [ ] Requer autenticação ou chave / Requires authentication or a key
- [ ] Tem limite de taxa conhecido / Has a known rate limit
- [ ] O uso é permitido pelos termos/robots do site (descreva) / Use is allowed by the site's terms/robots (describe)

## Dados disponíveis / Available data

Marque o que a fonte fornece: / Check what the source provides:

- [ ] Título / Title
- [ ] Empresa / Company
- [ ] URL da vaga / Job URL
- [ ] Descrição / Description
- [ ] Localização / Location
- [ ] Salário / Salary
- [ ] Data de publicação / Publication date
- [ ] Identificador externo estável / Stable external ID

## Exemplo de payload / Sample payload

Inclua um exemplo pequeno e **sem dados sensíveis** da resposta da API ou de um item da listagem HTML. / Include a small sample **without sensitive data** from the API response or an HTML listing item.

```json
{}
```

## Mapeamento para o JobScouter / Mapping to JobScouter

Como os campos acima viram `JobPayload`? Se algum campo não existir, o que usar como fallback? / How do the fields above map to `JobPayload`? If a field is missing, what should be used as a fallback?

## Você pretende implementar? / Do you plan to implement?

- [ ] Sim, quero abrir um PR. / Yes, I want to open a PR.
- [ ] Sim, mas preciso de orientação. / Yes, but I need guidance.
- [ ] Não, estou apenas sugerindo. / No, I am just suggesting.

## Critérios de aceite / Acceptance criteria

- [ ] Scraper registrado na CLI e na API. / Scraper registered in the CLI and API.
- [ ] Vagas sem campos mínimos são ignoradas com log, sem quebrar o ciclo. / Jobs missing minimum fields are skipped with a log, without breaking the cycle.
- [ ] Testes com `httpx.MockTransport` cobrindo resposta normal, vazia e erro HTTP. / Tests with `httpx.MockTransport` covering normal, empty, and HTTP error responses.
- [ ] Variáveis de ambiente (se houver) documentadas em `.env.example`. / Environment variables (if any) documented in `.env.example`.
- [ ] README atualizado com a nova fonte. / README updated with the new source.

## Contexto adicional / Additional context

Links, documentação da fonte, exemplos de resposta ou observações sobre rate limit. / Links, source documentation, sample responses, or notes about rate limits.
