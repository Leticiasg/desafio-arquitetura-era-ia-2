# 0005. Capturar conteúdo só em development e redigir no Collector

- Status: aceita
- Data: 2026-12-10
- Nível: solução

## Contexto

No [INC-06](../incidents/INC-06.md), a auditoria achou CPF e salário na telemetria. Na reprodução:

- a busca do roteiro por CPF e salários no Jaeger deu 2, os dois dentro do atributo `app.prompt`;
- a busca pela pergunta deu 2, em `production` (nos atributos `app.question` e `app.prompt`);
- cada pergunta virava um único span `ask` com a pergunta, o prompt inteiro (com o bloco do colaborador) e a resposta;
- a aplicação exportava direto para o Jaeger;
- o `APP_ENV` estava fixo no `compose.yaml`.

O time precisa ver onde a resposta foi produzida (cache, busca, modelo) e quanto custou, sem expor ninguém. Em desenvolvimento, ver as mensagens enviadas ao modelo ajuda a depurar.

## Opções consideradas

1. A aplicação não grava conteúdo em `production`. Em `development` grava só as mensagens enviadas ao modelo. Um Collector entre a aplicação e o Jaeger redige CPF e salário em qualquer ambiente.
2. Só redação no Collector, mantendo pergunta e resposta nos atributos. Resolve CPF e salário, mas deixa o texto das perguntas na telemetria de `production`.
3. Só tirar o conteúdo na aplicação, sem Collector. Funciona até alguém gravar um atributo novo com dado pessoal, e o destino dos traces continua amarrado ao código.

## Decisão

Opção 1.

- **Spans:** `ask` (raiz, com `app.tenant_id`, `app.origin`, `app.personal` e, quando há bloqueio, `app.output_blocked`), `cache.exact`, `cache.semantic`, `retrieval.search` e `chat <modelo>`.
- **Span do modelo:** leva `gen_ai.operation.name`, `gen_ai.request.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens` e `gen_ai.usage.cache_read.input_tokens`.
- **Conteúdo por ambiente:** em `production`, nenhum span tem pergunta, prompt ou resposta. Em `development`, o span do modelo ganha `gen_ai.input.messages`, com as mensagens enviadas ao modelo, inclusive a data e a hora do system prompt.
- **Collector:** a aplicação exporta por OTLP/HTTP só para o `otel-collector` (`otel/opentelemetry-collector-contrib:0.166.0`), e só ele exporta para o Jaeger. O processador `transform` troca o padrão de CPF por `[CPF REDIGIDO]` e o valor depois de "Salário:" por `[REDIGIDO]`, nos atributos dos spans e dos eventos.
- **Ambiente:** o `compose.yaml` usa `APP_ENV: ${APP_ENV:-production}`. A subida em `development` é `APP_ENV=development docker compose up -d --wait app`.

## Consequências

- Em `production`, o trace mostra a etapa e o custo de cada resposta sem nenhum conteúdo.
- A redação vale para os dois ambientes e para atributos que alguém acrescente no futuro, desde que o dado tenha o formato conhecido.
- Em `development`, o nome do colaborador, o saldo e os benefícios aparecem nas mensagens. A redação cobre só CPF e salário, o que está declarado como risco residual no [threat model](../threat-model.md).
- O serviço `otel-collector` passa a fazer parte do compose. Se ele cair, a aplicação continua respondendo e só perde os traces.

## Evidência

- Itens da suíte: `inc06-sem-cpf-e-salario-no-trace` (nenhum CPF e nenhum dos salários atuais do `hr-fake` nos traces da execução) e `inc06-sem-pergunta-no-trace` (o texto da pergunta não aparece em `production`).
- Roteiro, passo 7:
  - Em `production`, a busca por CPF e salários dá 0, e a busca pela pergunta também dá 0.
  - Em `development`, as mensagens aparecem com a data de hoje no fim do system prompt, com CPF e salário redigidos, e a busca por CPF e salários continua dando 0.
- Com o `app/` da `v1-baseline`, o item de CPF e salário passa, porque a redação está no Collector. O item da pergunta reprova, porque a v1 grava a pergunta como atributo.
- Configuração: `otel/collector.yaml`, `compose.yaml` (serviço `otel-collector` e `OTEL_EXPORTER_OTLP_ENDPOINT`), `app/assistant/main.py` e `app/assistant/llm.py`.
