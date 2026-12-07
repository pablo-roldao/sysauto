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
                        origem: str | None, vence_de: date | None = None, vence_ate: date | None = None) -> list[dict]:
    return conn.execute(
        """SELECT * FROM vw_contas_pagar
            WHERE (%(status)s::text IS NULL OR status = %(status)s)
              AND (%(origem)s::text IS NULL OR origem = %(origem)s)
              AND (%(de)s::date IS NULL OR vencimento >= %(de)s)
              AND (%(ate)s::date IS NULL OR vencimento <= %(ate)s)
              AND (%(busca)s::text IS NULL OR concat_ws(' ', favorecido, descricao) ILIKE '%%' || %(busca)s || '%%')
            ORDER BY vencimento, id""",
        {"status": status, "origem": origem, "busca": (busca or "").strip() or None, "de": vence_de, "ate": vence_ate},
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
                          origem: str | None, vence_de: date | None = None, vence_ate: date | None = None) -> list[dict]:
    return conn.execute(
        """SELECT * FROM vw_contas_receber
            WHERE (%(status)s::text IS NULL OR status = %(status)s)
              AND (%(origem)s::text IS NULL OR origem = %(origem)s)
              AND (%(de)s::date IS NULL OR vencimento >= %(de)s)
              AND (%(ate)s::date IS NULL OR vencimento <= %(ate)s)
              AND (%(busca)s::text IS NULL OR concat_ws(' ', devedor, descricao) ILIKE '%%' || %(busca)s || '%%')
            ORDER BY vencimento, id""",
        {"status": status, "origem": origem, "busca": (busca or "").strip() or None, "de": vence_de, "ate": vence_ate},
    ).fetchall()


# ---------------------------------------------------------------- baixas (RN-26)

TITULOS = {"pagar": ("contas_pagar", "vw_contas_pagar", "conta_pagar_id"),
           "receber": ("contas_receber", "vw_contas_receber", "conta_receber_id")}


def travar_titulo(conn: psycopg.Connection, tipo: str, titulo_id: int) -> dict | None:
    """Trava o título (duas baixas simultâneas não passam do saldo) e devolve a visão com saldo."""
    tabela, visao, _ = TITULOS[tipo]
    if conn.execute(f"SELECT id FROM {tabela} WHERE id = %s FOR UPDATE", (titulo_id,)).fetchone() is None:
        return None
    return conn.execute(f"SELECT * FROM {visao} WHERE id = %s", (titulo_id,)).fetchone()


def inserir_baixa(conn: psycopg.Connection, *, tipo: str, titulo_id: int, conta_financeira_id: int, valor: Decimal,
                  data_operacao: date, usuario_email: str, estorno_de: int | None = None,
                  motivo: str | None = None) -> int:
    coluna = TITULOS[tipo][2]
    return conn.execute(
        f"""INSERT INTO baixas ({coluna}, conta_financeira_id, valor, data_operacao, estorno_de, motivo, usuario_email)
            VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id""",
        (titulo_id, conta_financeira_id, valor, data_operacao, estorno_de, motivo, usuario_email),
    ).fetchone()["id"]


def obter_baixa(conn: psycopg.Connection, id_: int) -> dict | None:
    return conn.execute(
        """SELECT b.*, EXISTS (SELECT 1 FROM baixas e WHERE e.estorno_de = b.id) AS estornada
             FROM baixas b WHERE b.id = %s FOR UPDATE""",
        (id_,),
    ).fetchone()


def baixas_do_titulo(conn: psycopg.Connection, tipo: str, titulo_id: int) -> list[dict]:
    coluna = TITULOS[tipo][2]
    return conn.execute(
        f"""SELECT b.*, c.nome AS conta,
                   EXISTS (SELECT 1 FROM baixas e WHERE e.estorno_de = b.id) AS estornada
              FROM baixas b JOIN contas_financeiras c ON c.id = b.conta_financeira_id
             WHERE b.{coluna} = %s ORDER BY b.data_operacao, b.id""",
        (titulo_id,),
    ).fetchall()


# ---------------------------------------------------------------- aporte e transferência


def inserir_operacao(conn: psycopg.Connection, dados: dict, usuario_email: str) -> int:
    return _base.inserir(conn, "operacoes_caixa", dados, usuario_email)


def travar_operacao(conn: psycopg.Connection, id_: int) -> dict | None:
    return conn.execute("SELECT * FROM operacoes_caixa WHERE id = %s FOR UPDATE", (id_,)).fetchone()


def estornar_operacao(conn: psycopg.Connection, id_: int, motivo: str, usuario_email: str) -> None:
    conn.execute(
        """UPDATE operacoes_caixa SET estornada_em = now(), estornada_por = %s, motivo_estorno = %s
            WHERE id = %s AND estornada_em IS NULL""",
        (usuario_email, motivo, id_),
    )


def extrato(conn: psycopg.Connection, conta_id: int, inicio: date | None, fim: date | None) -> list[dict]:
    """Movimentações da conta no período, com o saldo corrido desde a primeira movimentação."""
    return conn.execute(
        """SELECT * FROM (
               SELECT m.*, sum(CASE WHEN m.tipo = 'entrada' THEN m.valor ELSE -m.valor END)
                               OVER (ORDER BY m.data_operacao, m.id) AS saldo_corrido
                 FROM movimentacoes_financeiras m WHERE m.conta_financeira_id = %(conta)s) x
            WHERE (%(inicio)s::date IS NULL OR data_operacao >= %(inicio)s)
              AND (%(fim)s::date IS NULL OR data_operacao <= %(fim)s)
            ORDER BY data_operacao, id""",
        {"conta": conta_id, "inicio": inicio, "fim": fim},
    ).fetchall()


# ---------------------------------------------------------------- fluxo de caixa


def movimentos_por_dia(conn: psycopg.Connection, inicio: date, fim: date, conta_id: int | None) -> list[dict]:
    return conn.execute(
        """SELECT data_operacao AS dia,
                  coalesce(sum(valor) FILTER (WHERE tipo = 'entrada'), 0) AS entradas,
                  coalesce(sum(valor) FILTER (WHERE tipo = 'saida'), 0) AS saidas
             FROM movimentacoes_financeiras
            WHERE data_operacao BETWEEN %(inicio)s AND %(fim)s
              AND (%(conta)s::bigint IS NULL OR conta_financeira_id = %(conta)s)
            GROUP BY data_operacao ORDER BY data_operacao""",
        {"inicio": inicio, "fim": fim, "conta": conta_id},
    ).fetchall()


def saldo_ate(conn: psycopg.Connection, dia: date, conta_id: int | None) -> Decimal:
    """Saldo acumulado até o fim do dia informado (todas as contas, ou uma)."""
    return conn.execute(
        """SELECT coalesce(sum(CASE WHEN tipo = 'entrada' THEN valor ELSE -valor END), 0) AS saldo
             FROM movimentacoes_financeiras
            WHERE data_operacao <= %(dia)s AND (%(conta)s::bigint IS NULL OR conta_financeira_id = %(conta)s)""",
        {"dia": dia, "conta": conta_id},
    ).fetchone()["saldo"]


def titulos_abertos_ate(conn: psycopg.Connection, ate: date) -> list[dict]:
    """Saldos em aberto (a receber +, a pagar −) por vencimento, até a data."""
    return conn.execute(
        """SELECT vencimento, 'receber' AS tipo, saldo FROM vw_contas_receber
            WHERE status IN ('aberta', 'vencida') AND vencimento <= %(ate)s
           UNION ALL
           SELECT vencimento, 'pagar' AS tipo, saldo FROM vw_contas_pagar
            WHERE status IN ('aberta', 'vencida') AND vencimento <= %(ate)s
           ORDER BY vencimento""",
        {"ate": ate},
    ).fetchall()
