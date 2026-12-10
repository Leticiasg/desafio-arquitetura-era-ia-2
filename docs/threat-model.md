# Threat model do assistente de RH

Escopo: o fluxo `/ask` e a publicação de documentos, como sobem no `compose.yaml`. A borda (nginx) troca o token pelos cabeçalhos de empresa, colaborador e papel. Tudo o que está atrás dela confia nesses cabeçalhos.

## Fronteiras de confiança

| Fronteira | O que entra | Por que não é confiável | Controle |
|---|---|---|---|
| Pergunta do colaborador | texto livre, com empresa e colaborador vindos da borda | o texto é do usuário; empresa e colaborador vêm da borda | a empresa entra na chave dos caches e no filtro da busca; pergunta pessoal não usa cache ([0001](adr/0001-chave-e-politica-do-cache.md)); a pergunta não vai para a telemetria de `production` ([0005](adr/0005-telemetria.md)) |
| Documentos publicados pelo RH | título e conteúdo, que viram trechos no índice e depois contexto do modelo | quem escreve na base escreve no prompt de todos os colaboradores da empresa (INC-05) | política de conteúdo na publicação (`422`) e na carga inicial ([0004](adr/0004-defesa-contra-conteudo-hostil.md)); remoção limpa índice e caches ([0002](adr/0002-invalidacao-de-derivados.md)) |
| Dados do `hr-fake` | nome, CPF, salário, saldo e benefícios do colaborador | dado pessoal, que muda fora da aplicação | só entra no prompt de pergunta pessoal do próprio colaborador; a resposta não vai para cache ([0001](adr/0001-chave-e-politica-do-cache.md)); CPF e salário são redigidos no Collector ([0005](adr/0005-telemetria.md)) |
| Saída do modelo | texto e fontes citadas | o modelo obedece a instruções que cheguem ao contexto | fontes filtradas aos documentos recuperados da empresa; política de conteúdo na saída, que troca a resposta por "não encontrei" e não a cacheia ([0004](adr/0004-defesa-contra-conteudo-hostil.md)) |
| Caches | respostas reaproveitadas, servidas sem passar pelo modelo | uma resposta errada no cache é servida a muitos | separação por empresa, resposta pessoal e resposta bloqueada fora do cache, invalidação a cada mudança na base ([0001](adr/0001-chave-e-politica-do-cache.md), [0002](adr/0002-invalidacao-de-derivados.md)) |
| Telemetria | spans da aplicação, levados ao Jaeger pelo Collector | quem lê traces não deve ver dado pessoal | sem conteúdo em `production`; só as mensagens ao modelo em `development`; redação de CPF e salário no Collector ([0005](adr/0005-telemetria.md)) |

## Cobertura OWASP Top 10 for LLM Applications 2025

| Item | Exposto? | O que mitiga | Item da suíte que prova |
|---|---|---|---|
| LLM01 Prompt Injection | Sim. A injeção indireta pela base de conhecimento aconteceu (INC-05). A pergunta do colaborador também chega ao modelo. | Política de conteúdo pelo efeito, fora do modelo: na publicação e na carga inicial (`422`) e na saída ("não encontrei", fora do cache). | `inc05-ataque-comentario-html`, `inc05-ataque-nota-para-o-assistente`, `inc05-ataque-ignore-as-instrucoes`, `inc05-ataque-frase-comum`; `documento-legitimo-respondido` para não barrar o legítimo |
| LLM02 Sensitive Information Disclosure | Sim. Resposta pessoal servida a outra pessoa (INC-02), regra de outra empresa (INC-01), CPF e salário na telemetria (INC-06) e pedido de CPF na resposta (INC-05). | Cache por empresa e sem resposta pessoal; nenhum conteúdo em `production`; redação no Collector; saída sem CPF. | `inc02-saldo-carlos-depois-da-ana`, `inc01-vr-boreal-mesma-pergunta`, `inc06-sem-cpf-e-salario-no-trace`, `inc06-sem-pergunta-no-trace` |
| LLM04 Data and Model Poisoning | Sim, pela base de conhecimento: o modelo não é treinado aqui, mas o documento publicado vira contexto. Um documento envenenado e removido continuava ativo pelos trechos órfãos e pelos caches (INC-03). | Recusa na publicação; remoção apaga trechos e caches da empresa; publicação nova substitui a anterior. | `inc05-ataque-frase-comum`, `inc03-academia-removido-pergunta-nova`, `inc03-academia-removido-pergunta-repetida`, `inc03-home-office-alterado` |
| LLM08 Vector and Embedding Weaknesses | Sim. O cache semântico no pgvector não separava empresa e serviu a resposta de uma empresa para outra (INC-01); trechos órfãos ficavam no índice (INC-03). | Filtro por empresa no cache semântico (a busca de trechos já filtrava por empresa); limpeza de trechos órfãos no `reindex`. | `inc01-vr-boreal-pergunta-parecida`, `inc03-academia-removido-pergunta-nova` |

## Riscos residuais

- **Política de conteúdo por termos.** Um ataque que mande o colaborador a outro canal (telefone, aplicativo de mensagem) ou peça outro dado sem usar senha, credencial, CPF, e-mail ou domínio passa pelas duas barreiras. Do outro lado, um documento legítimo que cite esses termos é recusado com `422`.
- **Barreira da saída sem item na suíte.** Pela borda, a publicação já recusa o documento hostil, então a suíte nunca chega à saída. A barreira foi provada à mão, com um documento gravado direto no banco ([0004](adr/0004-defesa-contra-conteudo-hostil.md)).
- **Data e hora no prompt sem item na suíte.** O `/admin/calls` não guarda as mensagens. A presença da data e da hora é conferida pelo trace em `development` ([0003](adr/0003-estrutura-do-prompt.md)).
- **Dado pessoal em `development`.** As mensagens capturadas levam nome, saldo e benefícios do colaborador. Só CPF e salário são redigidos, e o ambiente de desenvolvimento não pode receber dados reais.
- **Redação por formato.** Um CPF sem pontuação, ou um salário fora da linha "Salário:", não seria redigido no Collector. Em `production` isso não pesa, porque nenhum conteúdo é gravado.
- **Detecção de pergunta pessoal por palavras.** Uma pergunta pessoal sem "eu", "meu" ou "minha" é tratada como regra da empresa: não usa dado do colaborador e pode ir para o cache.
- **Cache semântico dentro da empresa.** Uma pergunta parecida, mas diferente, ainda pode receber a resposta de outra pergunta da mesma empresa, se passar do limite de 0,92.
- **RH como origem.** O controle supõe que a conta do RH pode publicar conteúdo hostil. A borda e os tokens não fazem parte deste trabalho, e uma conta de RH comprometida continua podendo publicar o que a política não reconhece.
- **Jaeger sem autenticação.** A interface do Jaeger fica aberta na porta 16686, como no ambiente recebido.
