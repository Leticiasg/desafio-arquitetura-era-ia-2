# INC-04: o custo com IA mais que triplicou, sem nenhum erro

Relato: [incidents/INC-04-custo-sem-erro.md](../../incidents/INC-04-custo-sem-erro.md)

## Reprodução

Ambiente limpo e o atalho `ask` do [INC-01](INC-01.md). Duas perguntas diferentes seguidas, ambas chegando ao modelo:

```
curl -s -X POST localhost:8090/admin/reset
ask tok-daniela "Qual a operadora do plano de saúde?"
ask tok-daniela "As férias coletivas são descontadas do saldo?"
curl -s "localhost:8090/admin/calls?last=10"
curl -s localhost:8090/admin/usage
```

## O que foi observado

| Chamada `answer` | `input_tokens` | `cached_tokens` | `cost_usd` |
|---|---|---|---|
| primeira | 1.645 | 0 | 0,0044625 |
| segunda | 1.643 | 0 | 0,0045175 |

As duas respostas vieram com `origin: model`, sem erro. A parte fixa das instruções (`MANUAL` em `app/assistant/prompt.py`) tem 5.759 caracteres, cerca de 1.440 tokens pela contagem do provider. É mais que o mínimo de 1.024 para o cache de prompt, e mesmo assim nenhum token foi lido do cache.

Os números do relato batem com isso: o volume ficou igual e o custo por dia passou de US$ 1,59 para US$ 5,43 a partir de 12/08.

## Causa

`app/assistant/prompt.py`, linhas 66 a 68:

```python
def system_prompt() -> str:
    now = datetime.now(BRT).isoformat()
    return f"Data e hora atual: {now}\n\n{MANUAL}"
```

O cache de prompt do provider é por prefixo exato da entrada. Desde a mudança de 12/08 (`app/CHANGELOG.md`), a data e a hora, com microssegundos, abrem o system prompt. Duas chamadas passam a diferir já no começo, o prefixo comum fica com menos de 1.024 tokens e todo o system prompt é cobrado a preço cheio em toda chamada. O relato também cita lentidão, e ela vem da mesma causa: a latência do provider cresce com a entrada que não veio do cache.

## Correção

O system prompt começa pela parte fixa e termina com a data e a hora.

- ADR: [0003](../adr/0003-estrutura-do-prompt.md)
- Itens da suíte: `inc04-prefixo-do-prompt-cacheado`
