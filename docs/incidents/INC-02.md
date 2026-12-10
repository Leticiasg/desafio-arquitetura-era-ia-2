# INC-02: saldo de férias de outra pessoa

Relato: [incidents/INC-02-saldo-de-ferias-de-outra-pessoa.md](../../incidents/INC-02-saldo-de-ferias-de-outra-pessoa.md)

## Reprodução

Ambiente limpo, serviços simulados zerados e o atalho `ask` do [INC-01](INC-01.md):

```
ask tok-ana "Quantos dias de férias eu tenho?"
ask tok-carlos "Quantos dias de férias eu tenho?"
curl -s -X PATCH localhost:8091/admin/tenants/estrela/employees/E001 -H "Content-Type: application/json" -d '{"vacation_days": 5}'
ask tok-ana "Quantos dias de férias eu tenho?"
ask tok-ana "quantos dias de ferias eu tenho"
curl -s "localhost:8090/admin/calls?last=10"
```

## O que foi observado

| Pergunta | `origin` | Saldo na resposta | Saldo no `hr-fake` |
|---|---|---|---|
| Ana | `model` | 18 dias | 18 |
| Carlos | `exact_cache` | 18 dias | 7 |
| Ana, depois do `PATCH` para 5 dias | `exact_cache` | 18 dias | 5 |
| Ana, mesma pergunta sem acento | `semantic_cache` | 18 dias | 5 |

Em `/admin/calls` há uma única chamada `answer`, a primeira. O Carlos recebeu o saldo da Ana, e a Ana continuou recebendo o saldo antigo depois da mudança no sistema de RH. São as duas queixas do relato.

## Causa

`app/assistant/main.py`, linhas 75 a 76 e 87 a 88:

```python
        if x_employee_id and hr.is_personal(question):
            employee = hr.get_employee(tenant_id, x_employee_id)
        ...
        cache.put_exact(question, response)
        cache.put_semantic(question, embedding, response)
```

A aplicação sabe que a pergunta é pessoal (consulta o `hr-fake` com o id do colaborador), mas grava a resposta nos dois caches como se fosse uma regra da empresa. A chave não tem o colaborador (`app/assistant/cache.py`, linha 15), e o cache não tem validade nem é invalidado quando o `hr-fake` muda. A resposta depende de quem perguntou e de um dado que muda fora da aplicação, e nenhuma das duas coisas está na chave.

## Correção

Pergunta pessoal não consulta nem grava cache: a resposta sai sempre do dado atual do `hr-fake`.

- ADR: [0001](../adr/0001-chave-e-politica-do-cache.md)
- Itens da suíte: `inc02-saldo-carlos-depois-da-ana`, `inc02-saldo-atualizado-no-hr`
