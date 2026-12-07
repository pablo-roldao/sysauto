"""SQL das despesas gerais (RN-27): o documento que gera as contas a pagar de origem 'despesa'."""

from __future__ import annotations

import psycopg

from repositories import _base


def listar(conn: psycopg.Connection, busca: str | None, categoria: str | None, situacao: str | None) -> list[dict]:
    return conn.execute(
        """SELECT * FROM vw_despesas
            WHERE (%(categoria)s::text IS NULL OR categoria = %(categoria)s)
              AND (%(situacao)s::text IS NULL OR situacao = %(situacao)s)
              AND (%(busca)s::text IS NULL OR concat_ws(' ', descricao, favorecido) ILIKE '%%' || %(busca)s || '%%')
            ORDER BY data_operacao DESC, id DESC""",
        {"categoria": categoria, "situacao": situacao, "busca": (busca or "").strip() or None},
    ).fetchall()


def obter(conn: psycopg.Connection, id_: int) -> dict | None:
    return conn.execute("SELECT * FROM vw_despesas WHERE id = %s", (id_,)).fetchone()


def travar(conn: psycopg.Connection, id_: int) -> dict | None:
    return conn.execute("SELECT * FROM despesas WHERE id = %s FOR UPDATE", (id_,)).fetchone()


def inserir(conn: psycopg.Connection, dados: dict, usuario_email: str) -> int:
    return _base.inserir(conn, "despesas", dados, usuario_email)


def cancelar(conn: psycopg.Connection, id_: int, motivo: str, usuario_email: str) -> None:
    conn.execute(
        """UPDATE despesas SET estornada_em = now(), estornada_por = %s, motivo_estorno = %s
            WHERE id = %s AND estornada_em IS NULL""",
        (usuario_email, motivo, id_),
    )
