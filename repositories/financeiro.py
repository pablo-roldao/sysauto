"""SQL do financeiro: contas financeiras, movimentações (imutáveis) e contas a pagar."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import psycopg

from repositories import _base

# ---------------------------------------------------------------- contas financeiras


def listar_contas(conn: psycopg.Connection, busca: str | None, incluir_inativos: bool) -> list[dict]:
    return conn.execute(
        """SELECT * FROM vw_saldo_contas_financeiras
            WHERE (%(inativos)s OR ativo)
              AND (%(busca)s::text IS NULL OR concat_ws(' ', nome, banco, agencia, conta) ILIKE '%%' || %(busca)s || '%%')
            ORDER BY nome""",
        {"inativos": incluir_inativos, "busca": (busca or "").strip() or None},
    ).fetchall()


def obter_conta(conn: psycopg.Connection, id_: int) -> dict | None:
    return conn.execute("SELECT * FROM vw_saldo_contas_financeiras WHERE id = %s", (id_,)).fetchone()


def inserir_conta(conn, dados, usuario_email) -> int:
    return _base.inserir(conn, "contas_financeiras", dados, usuario_email)


def atualizar_conta(conn, id_, dados, usuario_email) -> None:
    _base.atualizar(conn, "contas_financeiras", id_, dados, usuario_email)


def definir_conta_ativa(conn, id_, ativo, usuario_email) -> None:
    _base.definir_ativo(conn, "contas_financeiras", id_, ativo, usuario_email)


def excluir_ou_inativar_conta(conn, id_, usuario_email) -> str:
    return _base.excluir_ou_inativar(conn, "contas_financeiras", id_, usuario_email)


# ---------------------------------------------------------------- movimentações financeiras


def inserir_movimentacao(conn: psycopg.Connection, *, conta_financeira_id: int, tipo: str, valor: Decimal,
                         origem: str, documento_id: int, descricao: str, data_operacao: date,
                         usuario_email: str, estorno_de: int | None = None) -> int:
    return conn.execute(
        """INSERT INTO movimentacoes_financeiras
               (conta_financeira_id, tipo, valor, origem, documento_id, descricao, estorno_de,
                data_operacao, usuario_email)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
        (conta_financeira_id, tipo, valor, origem, documento_id, descricao, estorno_de,
         data_operacao, usuario_email),
    ).fetchone()["id"]


def movimentacoes_nao_estornadas(conn: psycopg.Connection, origem: str, documento_id: int) -> list[dict]:
    return conn.execute(
        """SELECT m.* FROM movimentacoes_financeiras m
            WHERE m.origem = %s AND m.documento_id = %s AND m.estorno_de IS NULL
              AND NOT EXISTS (SELECT 1 FROM movimentacoes_financeiras e WHERE e.estorno_de = m.id)
            ORDER BY m.id""",
        (origem, documento_id),
    ).fetchall()


def movimentacoes_do_documento(conn: psycopg.Connection, origem: str, documento_id: int) -> list[dict]:
    return conn.execute(
        """SELECT m.*, c.nome AS conta FROM movimentacoes_financeiras m
             JOIN contas_financeiras c ON c.id = m.conta_financeira_id
            WHERE m.origem = %s AND m.documento_id = %s ORDER BY m.id""",
        (origem, documento_id),
    ).fetchall()


# ---------------------------------------------------------------- contas a pagar


def inserir_conta_pagar(conn: psycopg.Connection, dados: dict, usuario_email: str) -> int:
    return _base.inserir(conn, "contas_pagar", dados, usuario_email)


def contas_pagar_dos_documentos(conn: psycopg.Connection, documentos: list[tuple[str, int]]) -> list[dict]:
    if not documentos:
        return []
    origens = [o for o, _ in documentos]
    ids = [d for _, d in documentos]
    return conn.execute(
        """SELECT * FROM vw_contas_pagar
            WHERE (origem, documento_id) IN (SELECT * FROM unnest(%s::text[], %s::bigint[]))
            ORDER BY vencimento, id""",
        (origens, ids),
    ).fetchall()


def estornar_contas_pagar(conn: psycopg.Connection, ids: list[int], motivo: str, usuario_email: str) -> None:
    """Marca o estorno (nunca altera valor nem apaga: RN-28)."""
    conn.execute(
        """UPDATE contas_pagar SET estornada_em = now(), estornada_por = %s, motivo_estorno = %s
            WHERE id = ANY(%s) AND estornada_em IS NULL""",
        (usuario_email, motivo, ids),
    )


def listar_contas_pagar(conn: psycopg.Connection, busca: str | None, status: str | None,
                        origem: str | None) -> list[dict]:
    return conn.execute(
        """SELECT * FROM vw_contas_pagar
            WHERE (%(status)s::text IS NULL OR status = %(status)s)
              AND (%(origem)s::text IS NULL OR origem = %(origem)s)
              AND (%(busca)s::text IS NULL OR concat_ws(' ', favorecido, descricao) ILIKE '%%' || %(busca)s || '%%')
            ORDER BY vencimento, id""",
        {"status": status, "origem": origem, "busca": (busca or "").strip() or None},
    ).fetchall()


# ---------------------------------------------------------------- contas a receber


def inserir_conta_receber(conn: psycopg.Connection, dados: dict, usuario_email: str) -> int:
    return _base.inserir(conn, "contas_receber", dados, usuario_email)


def contas_receber_dos_documentos(conn: psycopg.Connection, documentos: list[tuple[str, int]]) -> list[dict]:
    if not documentos:
        return []
    return conn.execute(
        """SELECT * FROM vw_contas_receber
            WHERE (origem, documento_id) IN (SELECT * FROM unnest(%s::text[], %s::bigint[]))
            ORDER BY vencimento, id""",
        ([o for o, _ in documentos], [d for _, d in documentos]),
    ).fetchall()


def estornar_contas_receber(conn: psycopg.Connection, ids: list[int], motivo: str, usuario_email: str) -> None:
    conn.execute(
        """UPDATE contas_receber SET estornada_em = now(), estornada_por = %s, motivo_estorno = %s
            WHERE id = ANY(%s) AND estornada_em IS NULL""",
        (usuario_email, motivo, ids),
    )


def listar_contas_receber(conn: psycopg.Connection, busca: str | None, status: str | None,
                          origem: str | None) -> list[dict]:
    return conn.execute(
        """SELECT * FROM vw_contas_receber
            WHERE (%(status)s::text IS NULL OR status = %(status)s)
              AND (%(origem)s::text IS NULL OR origem = %(origem)s)
              AND (%(busca)s::text IS NULL OR concat_ws(' ', devedor, descricao) ILIKE '%%' || %(busca)s || '%%')
            ORDER BY vencimento, id""",
        {"status": status, "origem": origem, "busca": (busca or "").strip() or None},
    ).fetchall()
