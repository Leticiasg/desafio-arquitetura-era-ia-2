# 0003. Pôr a parte fixa do prompt antes da data e hora

- Status: aceita
- Data: 2026-12-10
- Nível: software

## Contexto

No [INC-04](../incidents/INC-04.md), duas chamadas `answer` seguidas tiveram 1.645 e 1.643 tokens de entrada e `cached_tokens` 0. O system prompt começava com `Data e hora atual: <agora>` e só depois trazia o manual fixo, de 5.759 caracteres (cerca de 1.440 tokens).

O cache do provider compara o começo do prompt com o das chamadas recentes. Ele só conta a partir de 1.024 tokens iguais, em blocos de 128, e o trecho em cache custa 10% do preço. Como os segundos mudam a cada chamada, nenhum prefixo se repetia.

A data e a hora precisam continuar chegando ao modelo em toda chamada.

## Opções consideradas

1. Manter a mesma mensagem de sistema, com o manual primeiro e a data e a hora na última linha.
2. Mandar a data e a hora numa mensagem separada, depois do system prompt. O resultado no cache é o mesmo, com uma mensagem a mais para manter.
3. Arredondar a data para a hora cheia. O prefixo ainda mudaria a cada hora, e o modelo perderia a hora exata.

## Decisão

Opção 1. `system_prompt()` devolve o manual e, no fim, `Data e hora atual: <agora>`. O conteúdo é o mesmo, só muda a ordem. A pergunta, a empresa e o contexto continuam na mensagem do usuário, que vem depois.

## Consequências

- O prefixo fixo, com cerca de 1.440 tokens, se repete entre chamadas, e a parte em cache é cobrada a 10%.
- Qualquer texto variável que alguém puser no começo do system prompt zera o cache de novo. O item da suíte pega essa regressão.
- A suíte não consegue conferir que a data continua no prompt, porque o `/admin/calls` não guarda as mensagens. A conferência é pelo trace em `development` (ver [0005](0005-telemetria.md)) e está registrada como risco residual no [threat model](../threat-model.md).

## Evidência

- Item da suíte: `inc04-prefixo-do-prompt-cacheado`. Ele exige `cached_tokens >= 1024` na chamada `answer` mais recente.
- Roteiro, passo 5, em ambiente limpo: na segunda chamada `answer`, 1.643 tokens de entrada e 1.408 em cache.
- Em `development`, o atributo `gen_ai.input.messages` do span do modelo mostra o system prompt terminando em `Data e hora atual:` com a data e a hora do momento.
- Código: `app/assistant/prompt.py` (`system_prompt`).
