"""SQL dos cadastros simples: clientes, fornecedores, vendedores, acessórios, usuários."""

from __future__ import annotations

import psycopg

from repositories import _base

BUSCA = {
    "clientes": ("nome", "documento", "email", "telefone", "cidade"),
    "fornecedores": ("nome", "documento", "email", "telefone", "cidade", "tipo"),
    "vendedores": ("nome", "cpf", "email", "telefone"),
    "acessorios": ("codigo", "nome", "descricao"),
    "usuarios": ("nome", "email", "perfil"),
}


def listar(conn: psycopg.Connection, tabela: str, busca: str | None = None,
           incluir_inativos: bool = False, filtros: dict | None = None) -> list[dict]:
    return _base.listar(conn, tabela, BUSCA[tabela], busca, incluir_inativos, filtros=filtros)


obter = _base.obter
inserir = _base.inserir
atualizar = _base.atualizar
definir_ativo = _base.definir_ativo
excluir_ou_inativar = _base.excluir_ou_inativar


def usuario_por_email(conn: psycopg.Connection, email: str) -> dict | None:
    return conn.execute("SELECT * FROM usuarios WHERE email = %s", (email.lower(),)).fetchone()
