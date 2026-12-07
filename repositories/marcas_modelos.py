from __future__ import annotations

import psycopg

from repositories import _base


def obter_marca(conn: psycopg.Connection, id_: int) -> dict | None:
    return _base.obter(conn, "marcas", id_)


def obter_modelo(conn: psycopg.Connection, id_: int) -> dict | None:
    return _base.obter(conn, "modelos", id_)


def listar_marcas(conn: psycopg.Connection, busca: str | None = None, incluir_inativos: bool = False) -> list[dict]:
    return conn.execute(
        """SELECT m.*, (SELECT count(*) FROM modelos mo WHERE mo.marca_id = m.id AND mo.ativo) AS qtd_modelos
             FROM marcas m
            WHERE (%(inativos)s OR m.ativo)
              AND (%(busca)s::text IS NULL OR m.nome ILIKE '%%' || %(busca)s || '%%')
            ORDER BY m.nome""",
        {"inativos": incluir_inativos, "busca": (busca or "").strip() or None},
    ).fetchall()


def listar_modelos(conn: psycopg.Connection, marca_id: int | None = None, busca: str | None = None,
                   incluir_inativos: bool = False) -> list[dict]:
    return conn.execute(
        """SELECT mo.*, ma.nome AS marca
             FROM modelos mo JOIN marcas ma ON ma.id = mo.marca_id
            WHERE (%(inativos)s OR mo.ativo)
              AND (%(marca)s::bigint IS NULL OR mo.marca_id = %(marca)s)
              AND (%(busca)s::text IS NULL OR mo.nome ILIKE '%%' || %(busca)s || '%%')
            ORDER BY ma.nome, mo.nome""",
        {"inativos": incluir_inativos, "marca": marca_id, "busca": (busca or "").strip() or None},
    ).fetchall()


def inserir_marca(conn, dados, usuario_email):
    return _base.inserir(conn, "marcas", dados, usuario_email)


def inserir_modelo(conn, dados, usuario_email):
    return _base.inserir(conn, "modelos", dados, usuario_email)


def atualizar_marca(conn, id_, dados, usuario_email):
    _base.atualizar(conn, "marcas", id_, dados, usuario_email)


def atualizar_modelo(conn, id_, dados, usuario_email):
    _base.atualizar(conn, "modelos", id_, dados, usuario_email)
