"""Acesso por perfil (RN-30). Funções puras: a matriz abaixo é a fonte da verdade
para o menu (app.py) e para as telas só de consulta."""

from __future__ import annotations

EDITA = "E"
CONSULTA = "C"

# página -> {perfil: E (edita) | C (só consulta)}; perfil ausente = não vê.
MATRIZ: dict[str, dict[str, str]] = {
    "inicio":         {"admin": EDITA, "vendedor": EDITA, "financeiro": EDITA, "preparacao": EDITA},
    "clientes":       {"admin": EDITA, "vendedor": EDITA},
    "fornecedores":   {"admin": EDITA, "financeiro": EDITA, "preparacao": EDITA},
    "vendedores":     {"admin": EDITA},
    "marcas_modelos": {"admin": EDITA},
    "veiculos":       {"admin": EDITA, "vendedor": CONSULTA, "financeiro": CONSULTA, "preparacao": CONSULTA},
    "acessorios":     {"admin": EDITA, "vendedor": CONSULTA, "financeiro": CONSULTA, "preparacao": CONSULTA},
    "compras":        {"admin": EDITA, "financeiro": EDITA},
    "preparacao":     {"admin": EDITA, "preparacao": EDITA},
    "vendas":         {"admin": EDITA, "vendedor": EDITA},
    "contas_financeiras": {"admin": EDITA, "financeiro": EDITA},
    "contas_pagar":   {"admin": EDITA, "financeiro": EDITA},
    "contas_receber": {"admin": EDITA, "financeiro": EDITA},
    "despesas":       {"admin": EDITA, "financeiro": EDITA},
    "fluxo_caixa":    {"admin": EDITA, "financeiro": EDITA},
    "usuarios":       {"admin": EDITA},
}


def paginas_visiveis(perfil: str | None) -> set[str]:
    visiveis = {pagina for pagina, acessos in MATRIZ.items() if perfil in acessos}
    return visiveis | {"inicio"}


def pode_editar(perfil: str | None, pagina: str) -> bool:
    return MATRIZ.get(pagina, {}).get(perfil) == EDITA
