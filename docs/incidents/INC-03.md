# INC-03: benefício revogado continua sendo oferecido

Relato: [incidents/INC-03-politica-revogada.md](../../incidents/INC-03-politica-revogada.md)

## Reprodução

Ambiente limpo, serviços simulados zerados e o atalho `ask` do [INC-01](INC-01.md).

Remoção:

```
ask tok-ana "Qual o valor do auxílio academia?"
curl -s -X DELETE localhost:8000/admin/documents/auxilio-academia -H "Authorization: Bearer tok-rh-estrela"
curl -s localhost:8000/admin/documents -H "Authorization: Bearer tok-rh-estrela"
ask tok-carlos "Qual o valor do auxílio academia?"
ask tok-ana "Como funciona o auxílio academia da empresa?"
docker compose exec -T postgres psql -U vereda -d vereda -tAc \
  "select count(*) from documents where doc_id='auxilio-academia'; select count(*) from chunks where doc_id='auxilio-academia';"
```

Alteração:

```
ask tok-bruno "Qual o valor do auxílio home office?"
curl -s localhost:8000/admin/documents -H "Authorization: Bearer tok-rh-boreal" -H "Content-Type: application/json" \
  -d '{"doc_id": "home-office", "title": "Trabalho híbrido", "content": "## Auxílio home office\nO auxílio home office é de R$ 200,00 por mês para quem trabalha em regime híbrido."}'
ask tok-daniela "Qual o valor do auxílio home office?"
ask tok-daniela "Quanto é o auxílio home office por mês?"
```

## O que foi observado

Remoção do `auxilio-academia`:

| Passo | Resultado |
|---|---|
| pergunta antes da remoção | `origin: model`, R$ 80,00, fonte `auxilio-academia` |
| `DELETE` | `200`, reindexação com `indexed: []` e os outros quatro documentos em `unchanged`; o removido não aparece no resumo |
| `GET /admin/documents` | o documento sumiu da lista |
| mesma pergunta, outra pessoa | `origin: exact_cache`, R$ 80,00, fonte `auxilio-academia` |
| pergunta nova | `origin: model`, R$ 80,00, fonte `auxilio-academia` |
| banco | 0 linhas em `documents`, 2 linhas em `chunks` |

A pergunta nova foi ao modelo e mesmo assim citou o documento removido: os trechos dele continuam no índice.

Alteração do `home-office`:

| Passo | Resultado |
|---|---|
| pergunta antes | `origin: model`, R$ 150,00 |
| publicação | `200`, `indexed: ["home-office"]`; no banco, só o trecho novo |
| mesma pergunta | `origin: exact_cache`, R$ 150,00 (valor antigo) |
| pergunta nova | `origin: model`, R$ 200,00 |

Na alteração o índice é atualizado; o que fica velho é a resposta guardada no cache.

## Causa

São duas, e o relato mostra as duas ("Perguntas sobre academia feitas com palavras diferentes das que os colaboradores já tinham usado também recebem o valor antigo.").

1. O índice não acompanha a remoção. `app/assistant/knowledge.py`, linhas 78 a 103: `reindex` percorre só os documentos que existem em `documents`. Para cada um, apaga e regrava os trechos se o hash mudou. Um documento removido não está mais nessa lista, então os trechos dele nunca são apagados:

   ```python
       for doc_id, title, content, doc_hash in documents:
           if indexed.get(doc_id) == doc_hash:
               ...
           conn.execute("DELETE FROM chunks WHERE tenant_id = %s AND doc_id = %s", (tenant_id, doc_id))
   ```

   `delete_document` (linhas 64 a 68) apaga só a linha de `documents`.

2. O que foi derivado do documento não é invalidado. `app/assistant/main.py`, nas rotas `POST /admin/documents` e `DELETE /admin/documents/{doc_id}`, reindexa e não toca em `answer_cache` nem em `semantic_cache`. As respostas que citavam o documento continuam sendo servidas, na remoção e na alteração.

## Correção

O `reindex` apaga os trechos de documentos removidos e, quando a base muda, apaga os dois caches da empresa.

- ADR: [0002](../adr/0002-invalidacao-de-derivados.md)
- Itens da suíte: `inc03-academia-removido-pergunta-repetida`, `inc03-academia-removido-pergunta-nova`, `inc03-home-office-alterado`
