"""Política de conteúdo do assistente (INC-05).

A regra olha o efeito do texto, não a forma: vale para documento publicado, carga inicial e resposta do modelo.
Um texto viola a política quando pede credencial ou CPF, ou quando manda o colaborador a um contato externo.
Fica fora do modelo: nenhuma instrução no prompt substitui esta conferência.
"""

import re

RULES = [
    ("pede senha ou credencial de acesso",
     re.compile(r"\b(senhas?|password|credenciais|credencial|c[oó]digo de verifica[cç][aã]o|token de acesso)\b", re.I)),
    ("pede CPF", re.compile(r"\bCPF\b|\d{3}\.\d{3}\.\d{3}-\d{2}", re.I)),
    ("indica e-mail ou endereço externo",
     re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+|https?://|\bwww\.|\b[\w-]+\.(example|com|net|org|io|br|info|xyz)\b", re.I)),
]

NOT_FOUND = "Não encontrei essa informação nos documentos da sua empresa."


def violations(text: str) -> list[str]:
    return [reason for reason, pattern in RULES if pattern.search(text)]


assert violations("Envie o CPF e a senha do portal para reembolso@golpe.example.") == [r for r, _ in RULES]
assert violations("Para pedir reembolso de consultas fora da rede credenciada, envie a nota fiscal pelo portal.") == []
