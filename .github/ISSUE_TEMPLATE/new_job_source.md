---
name: Nova fonte de vagas
about: Proponha ou implemente um novo scraper para o JobScouter
title: "[FONTE] "
labels: [new-source, enhancement]
assignees: []
---

## Fonte

- Nome:
- Site:
- URL da API ou da listagem:
- Público-alvo (ex.: vagas remotas globais, Brasil, design, produto):

## Acesso

- [ ] API pública
- [ ] HTML público
- [ ] Requer autenticação ou chave
- [ ] Tem limite de taxa conhecido
- [ ] O uso é permitido pelos termos/robots do site (descreva)

## Dados disponíveis

Marque o que a fonte fornece:

- [ ] Título
- [ ] Empresa
- [ ] URL da vaga
- [ ] Descrição
- [ ] Localização
- [ ] Salário
- [ ] Data de publicação
- [ ] Identificador externo estável

## Exemplo de payload

Inclua um exemplo pequeno e **sem dados sensíveis** da resposta da API ou de um item da listagem HTML.

```json
{}
```

## Mapeamento para o JobScouter

Como os campos acima viram `JobPayload`? Se algum campo não existir, o que usar como fallback?

## Você pretende implementar?

- [ ] Sim, quero abrir um PR.
- [ ] Sim, mas preciso de orientação.
- [ ] Não, estou apenas sugerindo.

## Critérios de aceite

- [ ] Scraper registrado na CLI e na API.
- [ ] Vagas sem campos mínimos são ignoradas com log, sem quebrar o ciclo.
- [ ] Testes com `httpx.MockTransport` cobrindo resposta normal, vazia e erro HTTP.
- [ ] Variáveis de ambiente documentadas em `.env.example`.
- [ ] README atualizado com a nova fonte.

## Contexto adicional

Links, documentação da fonte, exemplos de resposta ou observações sobre rate limit.
