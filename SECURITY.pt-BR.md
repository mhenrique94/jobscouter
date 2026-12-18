<!-- Mantenha este documento em sincronia com SECURITY.md. -->

# Política de Segurança

[English](SECURITY.md) | **Português (pt-BR)**

## Versões suportadas

O JobScouter ainda está em evolução (pré-1.0). A branch `main` é a única versão suportada com correções de segurança. Não há releases estáveis no momento.

## Como reportar uma vulnerabilidade

**Não abra uma issue pública para relatar problemas de segurança.**

Use o canal privado do GitHub:

1. Acesse [Security → Report a vulnerability](https://github.com/mhenrique94/jobscouter/security/advisories/new).
2. Descreva o problema com o máximo de detalhes possível:
   - o que está vulnerável (endpoint, scraper, dashboard, container etc.);
   - impacto e cenário de exploração;
   - passos para reproduzir ou prova de conceito;
   - commit, branch ou versão afetada;
   - sugestão de correção, se tiver.
3. Não divulgue o problema publicamente até alinharmos a correção e a divulgação.

Se o relato for sobre **conduta** e não sobre segurança técnica, use o mesmo canal privado indicando “Conduta” no título, conforme o [Código de Conduta](./CODE_OF_CONDUCT.pt-BR.md).

## O que esperar

- Não temos um SLA formal, mas buscamos confirmar o recebimento em até 7 dias úteis.
- Vamos investigar, reproduzir e definir a correção com você.
- Se desejar, você será creditado na divulgação da correção.
- Divulgações coordenadas são bem-vindas; pedimos que aguarde a correção antes de publicar detalhes.

## Escopo

Fazem parte do escopo:

- API FastAPI e contratos de endpoints;
- scrapers e integrações HTTP;
- dashboard Next.js;
- configuração Docker/NGINX e CI;
- dependências e segredos do projeto;
- falhas que permitam vazamento de dados, execução remota, SSRF, injeção, XSS ou negação de serviço.

Fora do escopo:

- vulnerabilidades em sites de terceiros usados como fonte de vagas;
- limites de taxa ou bloqueios impostos por terceiros;
- engenharia social;
- testes de negação de serviço contra serviços de terceiros.

## Pesquisa de boa-fé

Aceitamos pesquisa de segurança de boa-fé. Ao testar:

- use dados e contas de teste;
- não acesse, altere ou exfiltre dados de outras pessoas;
- não degrade a disponibilidade do serviço;
- pare assim que confirmar o problema e reporte pelo canal privado.

## Para contribuidores

- Nunca commite `.env`, chaves, tokens ou senhas reais.
- Use apenas placeholders em `.env.example`.
- Ao compartilhar logs em issues ou PRs, remova credenciais, DSNs e headers de autorização.
- Se um segredo for exposto, avise os mantenedores imediatamente para rotação.
