"""SQL das vendas: orçamento/venda, itens, pagamentos e histórico de status."""

from __future__ import annotations

from datetime import date

import psycopg

from repositories import _base


def listar(conn: psycopg.Connection, busca: str | None, situacao: str | None) -> list[dict]:
    return conn.execute(
        """SELECT * FROM vw_vendas
            WHERE (%(situacao)s::text IS NULL OR situacao = %(situacao)s)
              AND (%(busca)s::text IS NULL
                   OR concat_ws(' ', cliente, vendedor, veiculos, acessorios, observacoes)
                      ILIKE '%%' || %(busca)s || '%%')
            ORDER BY coalesce(data_venda, data_operacao) DESC, id DESC""",
        {"situacao": situacao, "busca": (busca or "").strip() or None},
    ).fetchall()


def obter(conn: psycopg.Connection, id_: int) -> dict | None:
    return conn.execute("SELECT * FROM vw_vendas WHERE id = %s", (id_,)).fetchone()


def travar(conn: psycopg.Connection, id_: int) -> dict | None:
    return conn.execute("SELECT * FROM vendas WHERE id = %s FOR UPDATE", (id_,)).fetchone()


def inserir(conn: psycopg.Connection, dados: dict, usuario_email: str) -> int:
    return _base.inserir(conn, "vendas", dados, usuario_email)


def atualizar(conn: psycopg.Connection, id_: int, dados: dict, usuario_email: str) -> None:
    _base.atualizar(conn, "vendas", id_, dados, usuario_email)


def mudar_status(conn: psycopg.Connection, id_: int, anterior: str | None, novo: str, motivo: str | None,
                 data_operacao: date, usuario_email: str) -> None:
    if anterior is not None:
        conn.execute("UPDATE vendas SET status = %s, updated_at = now(), updated_por = %s WHERE id = %s",
                     (novo, usuario_email, id_))
    conn.execute(
        """INSERT INTO venda_status_historico
               (venda_id, status_anterior, status_novo, motivo, data_operacao, usuario_email)
           VALUES (%s, %s, %s, %s, %s, %s)""",
        (id_, anterior, novo, motivo, data_operacao, usuario_email),
    )


def substituir_itens(conn: psycopg.Connection, venda_id: int, itens: list[dict], usuario_email: str) -> None:
    """Só para orçamento (o service garante)."""
    conn.execute("DELETE FROM venda_itens WHERE venda_id = %s", (venda_id,))
    for item in itens:
        _base.inserir(conn, "venda_itens", {**item, "venda_id": venda_id}, usuario_email)


def substituir_pagamentos(conn: psycopg.Connection, venda_id: int, pagamentos: list[dict],
                          usuario_email: str) -> None:
    """Troca os pagamentos do orçamento; o sinal (já lançado no caixa) nunca é apagado."""
    conn.execute("DELETE FROM venda_pagamentos WHERE venda_id = %s AND NOT sinal", (venda_id,))
    for p in pagamentos:
        _base.inserir(conn, "venda_pagamentos", {**p, "venda_id": venda_id}, usuario_email)


def inserir_pagamento(conn: psycopg.Connection, dados: dict, usuario_email: str) -> int:
    return _base.inserir(conn, "venda_pagamentos", dados, usuario_email)


def itens(conn: psycopg.Connection, venda_id: int) -> list[dict]:
    return conn.execute(
        """SELECT i.*, ve.placa, ve.status AS veiculo_status, ve.ativo AS veiculo_ativo,
                  ma.nome || ' ' || mo.nome AS veiculo, ve.ano_modelo,
                  e.custo_acumulado AS custo_veiculo, e.custo_aquisicao,
                  a.codigo, a.nome AS acessorio
             FROM venda_itens i
             LEFT JOIN veiculos ve ON ve.id = i.veiculo_id
             LEFT JOIN modelos mo ON mo.id = ve.modelo_id
             LEFT JOIN marcas ma ON ma.id = mo.marca_id
             LEFT JOIN vw_estoque_veiculos e ON e.veiculo_id = i.veiculo_id
             LEFT JOIN acessorios a ON a.id = i.acessorio_id
            WHERE i.venda_id = %s ORDER BY i.veiculo_id IS NULL, i.id""",
        (venda_id,),
    ).fetchall()


def pagamentos(conn: psycopg.Connection, venda_id: int) -> list[dict]:
    return conn.execute(
        """SELECT p.*, c.nome AS conta, f.nome AS financeira, ve.placa AS placa_troca,
                  ma.nome || ' ' || mo.nome AS veiculo_troca, ve.status AS troca_status
             FROM venda_pagamentos p
             LEFT JOIN contas_financeiras c ON c.id = p.conta_financeira_id
             LEFT JOIN fornecedores f ON f.id = p.fornecedor_id
             LEFT JOIN veiculos ve ON ve.id = p.veiculo_id
             LEFT JOIN modelos mo ON mo.id = ve.modelo_id
             LEFT JOIN marcas ma ON ma.id = mo.marca_id
            WHERE p.venda_id = %s ORDER BY p.sinal DESC, p.id""",
        (venda_id,),
    ).fetchall()


def historico(conn: psycopg.Connection, venda_id: int) -> list[dict]:
    return conn.execute(
        "SELECT * FROM venda_status_historico WHERE venda_id = %s ORDER BY created_at, id", (venda_id,)
    ).fetchall()


def troca_em_outra_venda(conn: psycopg.Connection, veiculo_id: int, venda_id: int | None) -> bool:
    return conn.execute(
        """SELECT EXISTS (SELECT 1 FROM venda_pagamentos p JOIN vendas v ON v.id = p.venda_id
                           WHERE p.veiculo_id = %s AND v.status IN ('orcamento', 'aprovada')
                             AND v.id IS DISTINCT FROM %s) AS existe""",
        (veiculo_id, venda_id),
    ).fetchone()["existe"]


def orcamentos_vencidos_com_reserva(conn: psycopg.Connection) -> list[dict]:
    """Veículos ainda reservados por orçamentos vencidos (a liberar)."""
    return conn.execute(
        """SELECT v.id AS venda_id, v.valido_ate, i.veiculo_id
             FROM vendas v JOIN venda_itens i ON i.venda_id = v.id
             JOIN veiculos ve ON ve.id = i.veiculo_id
            WHERE v.status = 'orcamento' AND v.valido_ate < current_date AND ve.status = 'reservado'
              AND NOT EXISTS (SELECT 1 FROM venda_itens i2 JOIN vendas v2 ON v2.id = i2.venda_id
                               WHERE i2.veiculo_id = i.veiculo_id AND v2.status = 'orcamento'
                                 AND v2.valido_ate >= current_date)
            ORDER BY v.id
              FOR UPDATE OF ve""",
    ).fetchall()


def reservado_por_outro(conn: psycopg.Connection, veiculo_id: int, venda_id: int | None) -> bool:
    """O veículo está num outro orçamento ainda válido (quem reservou por último)."""
    return conn.execute(
        """SELECT EXISTS (SELECT 1 FROM venda_itens i JOIN vendas v ON v.id = i.venda_id
                           WHERE i.veiculo_id = %s AND v.status = 'orcamento' AND v.valido_ate >= current_date
                             AND v.id IS DISTINCT FROM %s) AS existe""",
        (veiculo_id, venda_id),
    ).fetchone()["existe"]


def definir_data_venda(conn: psycopg.Connection, id_: int, data_venda: date, usuario_email: str) -> None:
    conn.execute("UPDATE vendas SET data_venda = %s, updated_at = now(), updated_por = %s WHERE id = %s",
                 (data_venda, usuario_email, id_))


def veiculos_disponiveis(conn: psycopg.Connection) -> list[dict]:
    return conn.execute(
        """SELECT ve.id, ve.placa, ve.ano_modelo, ve.preco_venda, ve.status, ma.nome || ' ' || mo.nome AS veiculo,
                  e.custo_acumulado
             FROM veiculos ve JOIN modelos mo ON mo.id = ve.modelo_id JOIN marcas ma ON ma.id = mo.marca_id
             JOIN vw_estoque_veiculos e ON e.veiculo_id = ve.id
            WHERE ve.ativo AND ve.status IN ('disponivel', 'reservado')
            ORDER BY ma.nome, mo.nome, ve.placa""",
    ).fetchall()
