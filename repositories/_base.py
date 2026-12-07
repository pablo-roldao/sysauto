"""Helpers SQL genéricos para tabelas de cadastro. Nomes de tabela/coluna vêm sempre
do código (constantes), nunca do usuário; valores vão sempre como parâmetros."""

from __future__ import annotations

from typing import Any

import psycopg
from psycopg import sql


def listar(
    conn: psycopg.Connection,
    tabela: str,
    colunas_busca: tuple[str, ...],
    busca: str | None,
    incluir_inativos: bool,
    ordem: str = "nome",
    filtros: dict[str, Any] | None = None,
) -> list[dict]:
    condicoes: list[sql.Composable] = []
    params: list[Any] = []
    if not incluir_inativos:
        condicoes.append(sql.SQL("ativo"))
    if busca and busca.strip():
        termo = f"%{busca.strip()}%"
        ors = [sql.SQL("{}::text ILIKE %s").format(sql.Identifier(c)) for c in colunas_busca]
        condicoes.append(sql.SQL("(") + sql.SQL(" OR ").join(ors) + sql.SQL(")"))
        params.extend([termo] * len(colunas_busca))
    for coluna, valor in (filtros or {}).items():
        condicoes.append(sql.SQL("{} = %s").format(sql.Identifier(coluna)))
        params.append(valor)
    where = sql.SQL(" WHERE ") + sql.SQL(" AND ").join(condicoes) if condicoes else sql.SQL("")
    query = sql.SQL("SELECT * FROM {}{} ORDER BY {}").format(
        sql.Identifier(tabela), where, sql.Identifier(ordem)
    )
    return conn.execute(query, params).fetchall()


def obter(conn: psycopg.Connection, tabela: str, id_: int) -> dict | None:
    query = sql.SQL("SELECT * FROM {} WHERE id = %s").format(sql.Identifier(tabela))
    return conn.execute(query, (id_,)).fetchone()


def inserir(conn: psycopg.Connection, tabela: str, dados: dict[str, Any], usuario_email: str) -> int:
    dados = {**dados, "usuario_email": usuario_email}
    query = sql.SQL("INSERT INTO {} ({}) VALUES ({}) RETURNING id").format(
        sql.Identifier(tabela),
        sql.SQL(", ").join(map(sql.Identifier, dados)),
        sql.SQL(", ").join(sql.Placeholder() * len(dados)),
    )
    return conn.execute(query, list(dados.values())).fetchone()["id"]


def atualizar(conn: psycopg.Connection, tabela: str, id_: int, dados: dict[str, Any], usuario_email: str) -> None:
    sets = [sql.SQL("{} = %s").format(sql.Identifier(c)) for c in dados]
    sets.append(sql.SQL("updated_at = now(), updated_por = %s"))
    query = sql.SQL("UPDATE {} SET {} WHERE id = %s").format(
        sql.Identifier(tabela), sql.SQL(", ").join(sets)
    )
    cur = conn.execute(query, [*dados.values(), usuario_email, id_])
    if cur.rowcount == 0:
        raise LookupError(f"{tabela} {id_} não encontrado")


def definir_ativo(conn: psycopg.Connection, tabela: str, id_: int, ativo: bool, usuario_email: str) -> None:
    atualizar(conn, tabela, id_, {"ativo": ativo}, usuario_email)


def excluir_ou_inativar(conn: psycopg.Connection, tabela: str, id_: int, usuario_email: str) -> str:
    """Tenta excluir fisicamente; se alguma FK impedir (há movimentação), inativa.
    Retorna 'excluido' ou 'inativado'. Deve rodar dentro de uma transação."""
    query = sql.SQL("DELETE FROM {} WHERE id = %s").format(sql.Identifier(tabela))
    try:
        with conn.transaction():  # savepoint: a falha não aborta a transação externa
            cur = conn.execute(query, (id_,))
            if cur.rowcount == 0:
                raise LookupError(f"{tabela} {id_} não encontrado")
        return "excluido"
    except psycopg.errors.ForeignKeyViolation:
        definir_ativo(conn, tabela, id_, False, usuario_email)
        return "inativado"
