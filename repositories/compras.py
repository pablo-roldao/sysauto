"""SQL das compras de veículos e de acessórios (cabeçalho, linhas e histórico de status)."""

from __future__ import annotations

from datetime import date

import psycopg

from repositories import _base

LINHAS = ("compra_itens", "compra_pagamentos", "compra_debitos")


def listar(conn: psycopg.Connection, busca: str | None, status: str | None, tipo: str | None) -> list[dict]:
    return conn.execute(
        """SELECT * FROM vw_compras
            WHERE (%(status)s::text IS NULL OR status = %(status)s)
              AND (%(tipo)s::text IS NULL OR tipo = %(tipo)s)
              AND (%(busca)s::text IS NULL
                   OR concat_ws(' ', fornecedor, placa, veiculo, itens, observacoes) ILIKE '%%' || %(busca)s || '%%')
            ORDER BY data_operacao DESC, id DESC""",
        {"status": status, "tipo": tipo, "busca": (busca or "").strip() or None},
    ).fetchall()


def obter(conn: psycopg.Connection, id_: int) -> dict | None:
    return conn.execute("SELECT * FROM vw_compras WHERE id = %s", (id_,)).fetchone()


def travar(conn: psycopg.Connection, id_: int) -> dict | None:
    return conn.execute("SELECT * FROM compras WHERE id = %s FOR UPDATE", (id_,)).fetchone()


def inserir(conn: psycopg.Connection, dados: dict, usuario_email: str) -> int:
    return _base.inserir(conn, "compras", dados, usuario_email)


def atualizar(conn: psycopg.Connection, id_: int, dados: dict, usuario_email: str) -> None:
    _base.atualizar(conn, "compras", id_, dados, usuario_email)


def mudar_status(conn: psycopg.Connection, id_: int, anterior: str | None, novo: str, motivo: str | None,
                 data_operacao: date, usuario_email: str) -> None:
    if anterior is not None:
        conn.execute("UPDATE compras SET status = %s, updated_at = now(), updated_por = %s WHERE id = %s",
                     (novo, usuario_email, id_))
    conn.execute(
        """INSERT INTO compra_status_historico
               (compra_id, status_anterior, status_novo, motivo, data_operacao, usuario_email)
           VALUES (%s, %s, %s, %s, %s, %s)""",
        (id_, anterior, novo, motivo, data_operacao, usuario_email),
    )


def substituir_linhas(conn: psycopg.Connection, compra_id: int, tabela: str, linhas: list[dict],
                      usuario_email: str) -> None:
    """Só para rascunho (o service garante): troca as linhas pelas novas."""
    assert tabela in LINHAS
    conn.execute(f"DELETE FROM {tabela} WHERE compra_id = %s", (compra_id,))
    for linha in linhas:
        _base.inserir(conn, tabela, {**linha, "compra_id": compra_id}, usuario_email)


def itens(conn: psycopg.Connection, compra_id: int) -> list[dict]:
    return conn.execute(
        """SELECT i.*, a.codigo, a.nome FROM compra_itens i JOIN acessorios a ON a.id = i.acessorio_id
            WHERE i.compra_id = %s ORDER BY i.id""",
        (compra_id,),
    ).fetchall()


def pagamentos(conn: psycopg.Connection, compra_id: int) -> list[dict]:
    return conn.execute(
        """SELECT p.*, c.nome AS conta, c.ativo AS conta_ativa
             FROM compra_pagamentos p LEFT JOIN contas_financeiras c ON c.id = p.conta_financeira_id
            WHERE p.compra_id = %s ORDER BY p.id""",
        (compra_id,),
    ).fetchall()


def debitos(conn: psycopg.Connection, compra_id: int) -> list[dict]:
    return conn.execute("SELECT * FROM compra_debitos WHERE compra_id = %s ORDER BY id", (compra_id,)).fetchall()


def historico(conn: psycopg.Connection, compra_id: int) -> list[dict]:
    return conn.execute(
        "SELECT * FROM compra_status_historico WHERE compra_id = %s ORDER BY created_at, id", (compra_id,)
    ).fetchall()
