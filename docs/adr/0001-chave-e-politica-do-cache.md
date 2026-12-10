# 0001. Separar o cache por empresa e não cachear resposta pessoal

- Status: aceita
- Data: 2026-12-10
- Nível: solução

## Contexto

O assistente tem dois caches de resposta no Postgres: o exato (`answer_cache`, chave pela pergunta normalizada) e o semântico (`semantic_cache`, pgvector com limite de 0,92). Nenhum dos dois guardava a empresa ou o colaborador.

- [INC-01](../incidents/INC-01.md): o Bruno, da Boreal, recebeu do cache semântico o vale-refeição de R$ 35,00 da Estrela, e a Daniela recebeu a mesma resposta pelo cache exato. Houve uma única chamada `answer` para as três perguntas.
- [INC-02](../incidents/INC-02.md): o Carlos recebeu do cache os 18 dias de férias da Ana, quando o `hr-fake` dizia 7. Depois que o saldo da Ana mudou para 5, ela continuou recebendo 18.

A resposta a uma regra da empresa depende da empresa. A resposta a uma pergunta pessoal depende de quem pergunta e de um dado que muda fora da aplicação. Os caches precisam continuar existindo: sem eles, volta o custo do INC-04.

## Opções consideradas

1. Empresa na chave do cache exato e filtro por empresa no semântico; resposta pessoal fora dos dois caches.
2. Igual à 1, mas com a resposta pessoal no cache, usando o colaborador e o próprio dado do RH na chave. Para saber se o dado mudou, a aplicação teria de consultar o `hr-fake` em toda pergunta, e só economizaria a chamada ao modelo de uma pergunta que se repete pouco.
3. Igual à 1, mas com uma "versão da base" de cada empresa na chave em vez de apagar entradas (ver [0002](0002-invalidacao-de-derivados.md)).
4. Desligar os caches. Resolve os dois incidentes e devolve a fatura do INC-04.

## Decisão

Opção 1.

- A chave do cache exato passa a ser `sha256(empresa + "\n" + pergunta normalizada)`, e as duas tabelas ganham a coluna `tenant_id`.
- A busca no cache semântico só olha entradas da mesma empresa: `WHERE tenant_id = %s` antes do `ORDER BY` por distância.
- A pergunta é pessoal quando a borda informa o colaborador e o texto tem "eu", "meu", "minha" e variações. A detecção por palavras é a que já existia em `hr.is_personal`. Pergunta pessoal não consulta nenhum dos dois caches e não grava neles.

## Consequências

- Uma empresa nunca recebe resposta gerada com o contexto de outra. Dentro da empresa, o cache continua servindo a mesma regra a qualquer colaborador.
- Toda pergunta pessoal vai ao modelo. O custo extra fica limitado a esse tipo de pergunta, e o prefixo fixo do prompt continua aproveitando o cache do provider ([0003](0003-estrutura-do-prompt.md)).
- A detecção de pergunta pessoal continua por palavras. Uma pergunta pessoal escrita sem esses pronomes não consulta o `hr-fake`. A resposta sai sem dado de ninguém e pode ir para o cache da empresa: fica genérica, mas não vaza.
- O schema mudou. Quem já tinha o banco precisa subir com `docker compose down -v`.

## Evidência

- Itens da suíte: `inc01-vr-boreal-pergunta-parecida`, `inc01-vr-boreal-mesma-pergunta`, `inc02-saldo-carlos-depois-da-ana` e `inc02-saldo-atualizado-no-hr`. A verificação de não regressão `cache-mesma-empresa-outro-colaborador` exige que o Carlos receba do cache, sem chamada `answer` nova.
- Roteiro, passo 2, em ambiente limpo:
  - A Ana recebeu do `model`, com R$ 35,00.
  - O Bruno recebeu do `model`, com a fonte `vale-alimentacao` e sem R$ 35,00.
  - O Carlos recebeu do `exact_cache`, com R$ 35,00. O `/admin/calls` tinha 2 chamadas `answer` antes e depois da pergunta dele.
- Roteiro, passo 3: a Ana recebeu 18 dias e o Carlos 7. Depois do `PATCH`, o Carlos recebeu 5. As três respostas vieram do `model`.
- No trace, o span `ask` tem `app.personal`. Os spans `cache.exact` e `cache.semantic` só aparecem quando a pergunta não é pessoal.
- Código: `app/assistant/cache.py` (`exact_key`, `get_semantic`) e `app/assistant/main.py` (rota `/ask`).
