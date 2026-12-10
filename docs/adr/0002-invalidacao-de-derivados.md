# 0002. Atualizar índice e caches da empresa a cada mudança na base

- Status: aceita
- Data: 2026-12-10
- Nível: solução

## Contexto

No [INC-03](../incidents/INC-03.md), o RH removeu o `auxilio-academia`. O `reindex` respondeu `indexed: []`, e o documento sumiu da lista, mas:

- os 2 trechos dele continuaram na tabela `chunks`;
- o Carlos recebeu os R$ 80,00 do cache exato;
- uma pergunta nova foi ao modelo e respondeu R$ 80,00 a partir dos trechos órfãos.

Quando o RH trocou o home office de R$ 150,00 para R$ 200,00, a pergunta repetida continuou recebendo R$ 150,00 do cache.

Um documento gera três coisas derivadas: os trechos no índice, as respostas no cache exato e as respostas no cache semântico. Remover só o documento deixa as outras três vivas.

## Opções consideradas

1. Ao publicar ou remover, o `reindex` apaga os trechos de documentos que não existem mais, e apaga as duas camadas de cache da empresa quando algo foi indexado ou removido.
2. Apagar só as entradas de cache que citam o documento alterado. Não cobre a resposta "não encontrei", que não cita fonte e pode passar a ter resposta com um documento novo. Também não cobre a resposta que usou o documento sem citá-lo.
3. Pôr uma versão da base de cada empresa na chave dos caches, que sobe a cada publicação ou remoção. As entradas antigas ficam no banco sem uso, e a busca semântica teria de filtrar também pela versão.

## Decisão

Opção 1, dentro do `reindex`, que é o caminho único da publicação, da remoção e da carga inicial:

- trechos de `doc_id` que não estão mais em `documents` são apagados, e o resumo devolve `removed`;
- se algum documento foi indexado ou removido, `cache.clear_tenant` apaga as linhas da empresa em `answer_cache` e `semantic_cache`.

Apagar o cache da empresa inteira é mais simples do que descobrir quais respostas dependiam do documento, e não erra por falta.

## Consequências

- Depois de uma mudança na base, nenhuma resposta da empresa vem de antes da mudança, nem pelo índice, nem pelos caches.
- A primeira pergunta de cada tema depois de uma publicação vai ao modelo. Publicações são raras perto das perguntas, então o custo é pontual. A outra empresa não é afetada.
- Publicar de novo um documento sem mudança não apaga nada: o hash é o mesmo e o `reindex` o marca como `unchanged`.

## Evidência

- Itens da suíte: `inc03-academia-removido-pergunta-repetida`, `inc03-academia-removido-pergunta-nova` e `inc03-home-office-alterado`.
- Roteiro, passo 4, em ambiente limpo:
  - O `DELETE` devolve `"removed": ["auxilio-academia"]`.
  - O Carlos (pergunta repetida) e a Ana (pergunta nova) recebem resposta do `model`, sem fonte e sem R$ 80,00.
  - Ficam 0 linhas do documento em `chunks`.
  - Depois da publicação nova, a Daniela recebe R$ 200,00, sem R$ 150,00.
- Código: `app/assistant/knowledge.py` (`reindex`) e `app/assistant/cache.py` (`clear_tenant`).
