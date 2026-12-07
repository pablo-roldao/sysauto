from __future__ import annotations

import psycopg

from repositories import _base

COLUNAS_LISTA = """v.*, mo.nome AS modelo, ma.nome AS marca, ma.id AS marca_id"""


def listar(conn: psycopg.Connection, busca: str | None = None, incluir_inativos: bool = False,
           status: str | None = None) -> list[dict]:
    return conn.execute(
        f"""SELECT {COLUNAS_LISTA}
              FROM veiculos v
              JOIN modelos mo ON mo.id = v.modelo_id
              JOIN marcas ma ON ma.id = mo.marca_id
             WHERE (%(inativos)s OR v.ativo)
               AND (%(status)s::text IS NULL OR v.status = %(status)s)
               AND (%(busca)s::text IS NULL OR concat_ws(' ', v.placa, v.chassi, mo.nome, ma.nome, v.cor)
                    ILIKE '%%' || %(busca)s || '%%')
             ORDER BY v.created_at DESC""",
        {"inativos": incluir_inativos, "status": status, "busca": (busca or "").strip() or None},
    ).fetchall()


def obter(conn: psycopg.Connection, id_: int) -> dict | None:
    return conn.execute(
        f"""SELECT {COLUNAS_LISTA}
              FROM veiculos v
              JOIN modelos mo ON mo.id = v.modelo_id
              JOIN marcas ma ON ma.id = mo.marca_id
             WHERE v.id = %s""",
        (id_,),
    ).fetchone()


def inserir(conn, dados, usuario_email) -> int:
    return _base.inserir(conn, "veiculos", dados, usuario_email)


def atualizar(conn, id_, dados, usuario_email) -> None:
    _base.atualizar(conn, "veiculos", id_, dados, usuario_email)


def registrar_status(conn: psycopg.Connection, veiculo_id: int, anterior: str | None, novo: str,
                     motivo: str, usuario_email: str) -> None:
    conn.execute(
        """INSERT INTO veiculo_status_historico (veiculo_id, status_anterior, status_novo, motivo, usuario_email)
           VALUES (%s, %s, %s, %s, %s)""",
        (veiculo_id, anterior, novo, motivo, usuario_email),
    )


def historico(conn: psycopg.Connection, veiculo_id: int) -> list[dict]:
    return conn.execute(
        "SELECT * FROM veiculo_status_historico WHERE veiculo_id = %s ORDER BY created_at, id",
        (veiculo_id,),
    ).fetchall()


def definir_ativo(conn: psycopg.Connection, id_: int, ativo: bool, usuario_email: str) -> None:
    _base.definir_ativo(conn, "veiculos", id_, ativo, usuario_email)


def excluir_ou_inativar(conn: psycopg.Connection, id_: int, usuario_email: str) -> str:
    return _base.excluir_ou_inativar(conn, "veiculos", id_, usuario_email)
