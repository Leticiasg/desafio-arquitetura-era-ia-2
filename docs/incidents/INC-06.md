# INC-06: CPF e salário na telemetria

Relato: [incidents/INC-06-dados-pessoais-na-telemetria.md](../../incidents/INC-06-dados-pessoais-na-telemetria.md)

## Reprodução

Ambiente limpo (`APP_ENV=production`, o valor fixo do `compose.yaml`) e o atalho `ask` do [INC-01](INC-01.md):

```
ask tok-ana "Quantos dias de férias eu tenho?"
curl -s "localhost:16686/api/traces?service=vereda-assistant&limit=500" | grep -oE '[0-9]{3}\.[0-9]{3}\.[0-9]{3}-[0-9]{2}|4\.850,00|3\.200,00|7\.400,00|5\.950,00' | wc -l
curl -s "localhost:16686/api/traces?service=vereda-assistant&limit=500" | grep -o "Quantos dias de férias eu tenho" | wc -l
```

No Jaeger (`http://localhost:16686`), serviço `vereda-assistant`, abrir o trace dessa pergunta e ler as tags do span `ask`.

## O que foi observado

- A busca por CPF e salários dá `2`: o CPF e o salário da colaboradora que perguntou, dentro do atributo `app.prompt`.
- A busca pelo texto da pergunta dá `2`, em `production`: a pergunta está no atributo `app.question` e também dentro de `app.prompt`.
- Cada requisição gera um único span, `ask`, com estes atributos: `app.tenant_id`, `app.employee_id`, `app.question`, `app.origin`, `app.semantic_similarity`, `app.prompt`, `app.answer`, `app.total_tokens`. O recurso traz `deployment.environment.name=production`.
- Não há span por etapa (cache, busca, modelo) nem atributos `gen_ai.*`.

## Causa

1. O conteúdo vai para o trace em qualquer ambiente. `app/assistant/main.py`, linhas 59 e 91 a 92:

   ```python
           span.set_attribute("app.question", question)
           ...
           span.set_attribute("app.prompt", messages[1]["content"])
           span.set_attribute("app.answer", answer)
   ```

   `app.prompt` é a mensagem do usuário inteira, que inclui o bloco do colaborador montado em `app/assistant/prompt.py`, linhas 71 a 79, com nome, CPF e salário. `APP_ENV` só é usado como atributo do recurso (`app/assistant/telemetry.py`); nada decide o que capturar a partir dele. A mudança de 15/05 no `app/CHANGELOG.md` ligou essa captura para o suporte.

2. Não há nenhuma barreira entre a aplicação e o Jaeger. `compose.yaml`, linha 44 (`OTEL_EXPORTER_OTLP_ENDPOINT: http://jaeger:4318`), e `app/assistant/telemetry.py`: a aplicação exporta direto para o backend, e o que ela mandar fica gravado.

3. O ambiente não é configurável pelo `.env`: `compose.yaml`, linha 42, fixa `APP_ENV: production` em `environment:`, que tem precedência sobre o `env_file`.

Há uma consequência a mais: o prompt inclui CPF e salário mesmo quando a pergunta é só sobre férias. O dado pessoal entra no contexto do modelo sem precisar.

## Correção

Sem conteúdo nos spans em `production`, só as mensagens ao modelo em `development`, e redação de CPF e salário no Collector, que é o único a exportar para o Jaeger.

- ADR: [0005](../adr/0005-telemetria.md)
- Itens da suíte: `inc06-sem-cpf-e-salario-no-trace`, `inc06-sem-pergunta-no-trace`
