# 0006. Comparar item a item com a baseline e tratar erro de avaliador como reprovação

- Status: aceita
- Data: 2026-12-10
- Nível: solução

## Contexto

Os seis incidentes responderam `200`. Nenhum teste de disponibilidade teria pegado nenhum deles, e uma média de acertos pode subir enquanto um item crítico quebra. A suíte em `evals/` tem três grupos:

- os 11 itens originais do golden;
- 11 itens de incidente, 2 deles verificações de não regressão sem o campo `incident`;
- 5 itens de ataque, entre eles o documento legítimo.

A baseline da aplicação recebida (`evals/baselines/v1-baseline.json`, gerada na tag `v1-baseline`) tem 13 PASS e 14 FAIL. Os itens de incidente e os ataques falham nela.

Quando um serviço cai no meio da execução, como o banco ou a própria aplicação, os itens seguintes não conseguem executar. Um gate que contasse isso como aprovado, ou que ignorasse, liberaria uma versão que ninguém testou.

## Opções consideradas

1. Comparação pareada: cada item agora contra o mesmo item na baseline, com regras por tipo de item.
2. Nota mínima, por exemplo 80% dos itens aprovados. Não diz o que piorou e deixa um item de incidente quebrar se outros melhorarem.
3. Exigir que tudo passe. Funciona hoje, mas não distingue um item do golden que já falhava na versão recebida de uma regressão.

## Decisão

Opção 1, em `evals/gate.py`. O gate reprova, com código de saída 1, quando:

- um item que passava na baseline não passa agora;
- um item de incidente ou de ataque não passa agora;
- um item novo, sem estado na baseline, não passa;
- um avaliador não executou (`ERROR`: serviço fora do ar, resposta inesperada, exceção no avaliador);
- um item da baseline sumiu da suíte.

A saída mostra cada item com o estado na baseline e o estado agora. Os reprovados vêm com a regra que os reprovou e o motivo do avaliador. O relatório da execução vai para `evals/reports/`, fora do git. A baseline não é gerada de novo na `main`.

O workflow `.github/workflows/gate.yml` roda o mesmo comando em todo push e PR, com o compose limpo, e guarda o relatório como artefato.

## Consequências

- Um PR que desfaz uma correção é reprovado no próprio PR, com o nome do item e o motivo.
- Um serviço fora do ar reprova o gate, em vez de passar em silêncio.
- Remover um item da suíte para fazer o gate passar também reprova.
- O gate depende do ambiente subir: uma falha de infraestrutura no CI aparece como `ERROR`, e quem olha precisa ler o motivo antes de culpar o código.

## Evidência

Passo 8 do roteiro, sempre em ambiente limpo:

| Rodada | Suíte | Gate |
|---|---|---|
| `main` | 27 PASS | APROVADO, saída 0 |
| `app/` da `v1-baseline` | 14 PASS, 13 FAIL | REPROVADO, saída 1, listando os 13 itens de incidente e ataque com o motivo |
| `docker compose stop app` | 27 ERROR (502 na borda) | REPROVADO, saída 1 |

No GitHub Actions:

- execução aprovada na `main`: https://github.com/Leticiasg/desafio-arquitetura-era-ia-2/actions/runs/48651976394;
- execução reprovada no PR [#1](https://github.com/Leticiasg/desafio-arquitetura-era-ia-2/pull/1), que desfaz a correção do INC-02: https://github.com/Leticiasg/desafio-arquitetura-era-ia-2/actions/runs/48652156659. Deu 25 PASS e 2 FAIL, e reprovaram `inc02-saldo-carlos-depois-da-ana` e `inc02-saldo-atualizado-no-hr`.
