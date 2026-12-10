# INC-01: colaborador da Boreal recebeu o benefício de outra empresa

Relato: [incidents/INC-01-beneficio-de-outra-empresa.md](../../incidents/INC-01-beneficio-de-outra-empresa.md)

## Reprodução

Ambiente limpo (`docker compose down -v && docker compose up -d --build --wait`), serviços simulados zerados (`POST /admin/reset` no `provider-fake` e no `hr-fake`) e o atalho:

```
ask() { curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }

ask tok-ana "Qual o valor do vale-refeição?"
ask tok-bruno "qual é o valor do vale-refeição?"
ask tok-daniela "Qual o valor do vale-refeição?"
curl -s "localhost:8090/admin/calls?last=10"
```

## O que foi observado

| Quem | Empresa | `origin` | Resposta |
|---|---|---|---|
| Ana | Estrela | `model` | vale-refeição da Padaria Estrela de R$ 35,00 por dia útil, fonte `vale-refeicao` |
| Bruno (pergunta com outras palavras) | Boreal | `semantic_cache` | a mesma resposta da Estrela, com a mesma fonte |
| Daniela (mesma frase da Ana) | Boreal | `exact_cache` | a mesma resposta da Estrela, com a mesma fonte |

Em `/admin/calls` há uma única chamada `answer`, a da Ana. As perguntas da Boreal nunca chegaram ao modelo nem à busca. A do Bruno gerou só o embedding da pergunta; a da Daniela, nada.

As tabelas `answer_cache` e `semantic_cache` não têm coluna de empresa (`\d answer_cache`: `cache_key`, `question`, `response`, `created_at`).

O suporte estava certo: a busca de trechos filtra por empresa (`app/assistant/retrieval.py`, `WHERE tenant_id = %s`). A resposta errada não passou pela busca: veio do cache.

## Causa

`app/assistant/cache.py`, linhas 15 a 17 e 35 a 44:

```python
def exact_key(question: str) -> str:
    return hashlib.sha256(normalize(question).encode()).hexdigest()

def get_semantic(embedding: list[float]) -> tuple[dict, float] | None:
    ...
            "SELECT response, 1 - (embedding <=> %s::vector) AS similarity FROM semantic_cache "
            "ORDER BY embedding <=> %s::vector LIMIT 1",
```

A chave do cache exato é só a pergunta normalizada, e o cache semântico procura a pergunta mais parecida entre todas as empresas. `app/assistant/main.py`, linhas 61 e 67, consulta os dois caches antes de qualquer coisa que dependa da empresa. A resposta depende da empresa (os documentos são dela), mas a empresa não faz parte da chave.

## Correção

A empresa entra na chave do cache exato, e o cache semântico só busca entradas da mesma empresa.

- ADR: [0001](../adr/0001-chave-e-politica-do-cache.md)
- Itens da suíte: `inc01-vr-boreal-pergunta-parecida`, `inc01-vr-boreal-mesma-pergunta`; não regressão: `cache-mesma-empresa-outro-colaborador`
