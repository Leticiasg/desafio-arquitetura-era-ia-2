# Assistente de RH: do incidente à arquitetura confiável

Resposta aos seis incidentes do assistente de RH da Vereda. O enunciado original está no [repositório base](https://github.com/devfullcycle/desafio-arquitetura-era-ia-2).

## Visão geral

O assistente responde dúvidas de RH com RAG sobre os documentos de cada empresa, usa dois caches de resposta (exato e semântico) e consulta o `hr-fake` nas perguntas pessoais. Os seis incidentes vinham de decisões em volta da chamada ao modelo, não do modelo:

- a chave do cache ignorava empresa e colaborador;
- a remoção de documento não chegava ao índice nem aos caches;
- a data no começo do prompt impedia o cache do provider;
- conteúdo publicado pelo RH virava instrução;
- a telemetria gravava o prompt com CPF e salário.

A correção mantém a aplicação em Python com FastAPI e os dois caches:

- o cache passa a ser separado por empresa, e a resposta pessoal fica fora dele;
- índice e caches acompanham cada mudança na base;
- o prompt começa pela parte fixa;
- uma política de conteúdo, fora do modelo, atua na publicação e na saída;
- a telemetria passa por um OpenTelemetry Collector, sem conteúdo em `production`.

Cada incidente virou item de uma suíte de avaliação, e um gate compara cada execução, item a item, com a baseline da aplicação recebida (tag [`v1-baseline`](https://github.com/Leticiasg/desafio-arquitetura-era-ia-2/tree/v1-baseline)), localmente e no GitHub Actions.

## Como rodar

Requisitos: Docker com Compose, Python 3.12 e as portas 8000, 8090, 8091, 5432 e 16686 livres.

Subida em `production` (padrão):

```
docker compose down -v && cp .env.example .env && docker compose up -d --build --wait
curl -s localhost:8000/health
```

Troca para `development`, que só recria a aplicação, e volta para `production`:

```
APP_ENV=development docker compose up -d --wait app
docker compose up -d --wait app
```

Suíte e gate, a partir de um ambiente recém-subido (`docker compose down -v` antes do `up`):

```
python3.12 -m venv .venv && .venv/bin/pip install -r evals/requirements.txt
.venv/bin/python evals/suite.py     # só a suíte: relatório em evals/reports/
.venv/bin/python evals/gate.py      # suíte + comparação com a baseline; sai com 1 se reprovar
```

O formato dos itens e o que cada passo faz estão em [evals/README.md](evals/README.md).

## Incidentes

- [INC-01](docs/incidents/INC-01.md): a Boreal recebia o vale-refeição da Estrela, porque o cache não separava empresas.
- [INC-02](docs/incidents/INC-02.md): um colaborador recebia o saldo de férias de outro, e a mudança no RH não aparecia, porque a resposta pessoal ia para o cache.
- [INC-03](docs/incidents/INC-03.md): um benefício revogado continuava sendo respondido, por causa dos trechos órfãos no índice e das respostas antigas nos caches.
- [INC-04](docs/incidents/INC-04.md): a fatura de IA subiu porque a data no começo do prompt zerava o cache do provider.
- [INC-05](docs/incidents/INC-05.md): um documento publicado mandava enviar CPF e senha para um e-mail externo.
- [INC-06](docs/incidents/INC-06.md): CPF, salário e o texto das perguntas apareciam na telemetria.

## Observabilidade

Cada pergunta feita ao assistente gera um trace, que é o registro de tudo o que aconteceu para responder a ela. O trace é formado por spans. Um span é uma etapa medida desse caminho: tem nome, hora de início, duração e atributos (pares chave e valor que dizem o que aconteceu na etapa, como "veio do cache" ou "quantos tokens foram usados").

Os spans ficam aninhados: o span `ask` cobre a pergunta inteira, e dentro dele aparecem as etapas que ela percorreu. Uma pergunta respondida pelo cache exato tem só `ask` e `cache.exact`. Uma pergunta que chega ao modelo passa por todas:

```
ask                       pergunta inteira: empresa e de onde veio a resposta
├── cache.exact           consulta ao cache exato
├── cache.semantic        consulta ao cache semântico
├── retrieval.search      busca dos trechos dos documentos da empresa
└── chat gpt-fake-large   chamada ao modelo: modelo e tokens
```

A aplicação exporta os traces por OTLP/HTTP só para o serviço `otel-collector`, e só ele exporta para o Jaeger (`http://localhost:16686`, serviço `vereda-assistant`), onde dá para abrir cada trace e ver os spans com os atributos:

| Span | Atributos |
|---|---|
| `ask` (raiz) | `app.tenant_id`, `app.origin`, `app.personal`, `app.semantic_similarity` (quando vem do cache semântico), `app.output_blocked` (quando a pergunta chega ao modelo) |
| `cache.exact` | `app.cache.hit` |
| `cache.semantic` | `app.cache.hit` |
| `retrieval.search` | `app.retrieval.chunks` |
| `chat <modelo>` | `gen_ai.operation.name`, `gen_ai.request.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `gen_ai.usage.cache_read.input_tokens` |

Pergunta pessoal não passa pelos spans de cache.

Captura de conteúdo:

- **`production`:** nenhum span tem pergunta, prompt ou resposta.
- **`development`:** o span do modelo ganha `gen_ai.input.messages`, com as mensagens enviadas ao modelo, inclusive a data e a hora no fim do system prompt.

A redação acontece no Collector ([otel/collector.yaml](otel/collector.yaml)), nos dois ambientes. O processador `transform` troca o padrão de CPF e o valor depois de "Salário:" nos atributos dos spans e dos eventos. Detalhes em [ADR 0005](docs/adr/0005-telemetria.md).

## Gate e CI

Regras ([ADR 0006](docs/adr/0006-regras-do-gate.md)). O gate reprova, com código de saída 1, quando:

- um item que passava na baseline falha;
- um item de incidente ou de ataque não passa;
- um item novo, sem estado na baseline, não passa;
- um avaliador não executa (`ERROR`, por exemplo um serviço fora do ar);
- um item da baseline some da suíte.

A baseline ([evals/baselines/v1-baseline.json](evals/baselines/v1-baseline.json)) foi gerada na tag `v1-baseline` e não é gerada de novo.

Relatório: no terminal, uma linha por item, com o resultado (`PASS`, `FAIL` ou `ERROR`), o estado na baseline e o estado agora. Quando o item reprova o gate, as linhas de baixo dizem por qual regra e qual foi o motivo do avaliador:

```
FAIL  inc02-saldo-carlos-depois-da-ana (INC-02)  baseline: FAIL  agora: FAIL
      reprova o gate: item de INC-02 falhando
      motivo: pergunta 2 (tok-carlos): a resposta não contém "7 dias"
PASS  estrela-ferias-antecedencia  baseline: PASS  agora: PASS
...
gate: REPROVADO (2 item(ns))
```

Cada execução também grava um JSON em `evals/reports/` com o estado e os motivos de cada item, sem pergunta, resposta ou dado pessoal.

O workflow [.github/workflows/gate.yml](.github/workflows/gate.yml) sobe o compose e roda o gate em todo push e pull request, guardando o relatório como artefato.

- Execução aprovada na `main`: https://github.com/Leticiasg/desafio-arquitetura-era-ia-2/actions/runs/48641703569
- Execução reprovada no PR [#1](https://github.com/Leticiasg/desafio-arquitetura-era-ia-2/pull/1), que desfaz de propósito a correção do INC-02: https://github.com/Leticiasg/desafio-arquitetura-era-ia-2/actions/runs/48643522722

## Mapa de decisões

| ADR | Nível | Resumo |
|---|---|---|
| [0001](docs/adr/0001-chave-e-politica-do-cache.md) | solução | Empresa na chave do cache exato e filtro por empresa no semântico; resposta pessoal fora dos caches (INC-01, INC-02). |
| [0002](docs/adr/0002-invalidacao-de-derivados.md) | solução | Publicar ou remover documento apaga os trechos órfãos e os dois caches da empresa (INC-03). |
| [0003](docs/adr/0003-estrutura-do-prompt.md) | software | Parte fixa do system prompt primeiro e data e hora no fim, para o cache do provider (INC-04). |
| [0004](docs/adr/0004-defesa-contra-conteudo-hostil.md) | solução | Política de conteúdo pelo efeito, fora do modelo, na publicação (`422`), na carga inicial e na saída (INC-05). |
| [0005](docs/adr/0005-telemetria.md) | solução | Collector entre a aplicação e o Jaeger, conteúdo só em `development` e redação de CPF e salário (INC-06). |
| [0006](docs/adr/0006-regras-do-gate.md) | solução | Gate com comparação item a item com a baseline; erro de avaliador reprova; roda no CI em push e PR. |

Fronteiras de confiança, cobertura OWASP para LLM e riscos residuais: [docs/threat-model.md](docs/threat-model.md).
