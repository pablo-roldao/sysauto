"""SQL da preparação: serviços (com histórico de status) e peças aplicadas no veículo."""

from __future__ import annotations

from datetime import date

import psycopg

from repositories import _base


def listar_servicos(conn: psycopg.Connection, veiculo_id: int) -> list[dict]:
    return conn.execute(
        "SELECT * FROM vw_servicos_preparacao WHERE veiculo_id = %s ORDER BY data_operacao, id", (veiculo_id,)
    ).fetchall()


def obter_servico(conn: psycopg.Connection, id_: int) -> dict | None:
    return conn.execute("SELECT * FROM vw_servicos_preparacao WHERE id = %s", (id_,)).fetchone()


def travar_servico(conn: psycopg.Connection, id_: int) -> dict | None:
    return conn.execute("SELECT * FROM servicos_preparacao WHERE id = %s FOR UPDATE", (id_,)).fetchone()


def inserir_servico(conn: psycopg.Connection, dados: dict, usuario_email: str) -> int:
    return _base.inserir(conn, "servicos_preparacao", dados, usuario_email)


def atualizar_servico(conn: psycopg.Connection, id_: int, dados: dict, usuario_email: str) -> None:
    _base.atualizar(conn, "servicos_preparacao", id_, dados, usuario_email)


def mudar_status_servico(conn: psycopg.Connection, id_: int, anterior: str | None, novo: str, motivo: str | None,
                         data_operacao: date, usuario_email: str) -> None:
    if anterior is not None:
        conn.execute("UPDATE servicos_preparacao SET status = %s, updated_at = now(), updated_por = %s WHERE id = %s",
                     (novo, usuario_email, id_))
    conn.execute(
        """INSERT INTO servico_status_historico
               (servico_id, status_anterior, status_novo, motivo, data_operacao, usuario_email)
           VALUES (%s, %s, %s, %s, %s, %s)""",
        (id_, anterior, novo, motivo, data_operacao, usuario_email),
    )


def historico_servicos(conn: psycopg.Connection, veiculo_id: int) -> list[dict]:
    return conn.execute(
        """SELECT h.*, s.descricao FROM servico_status_historico h
             JOIN servicos_preparacao s ON s.id = h.servico_id
            WHERE s.veiculo_id = %s ORDER BY h.created_at, h.id""",
        (veiculo_id,),
    ).fetchall()


def contar_abertos(conn: psycopg.Connection, veiculo_id: int) -> int:
    return conn.execute(
        """SELECT count(*) AS n FROM servicos_preparacao
            WHERE veiculo_id = %s AND status IN ('a_fazer', 'em_andamento')""",
        (veiculo_id,),
    ).fetchone()["n"]


def tem_preparacao(conn: psycopg.Connection, veiculo_id: int) -> bool:
    """Serviço não cancelado ou peça ainda aplicada (saída de 'preparacao' sem estorno)."""
    return conn.execute(
        """SELECT EXISTS (SELECT 1 FROM servicos_preparacao WHERE veiculo_id = %(v)s AND status <> 'cancelado')
               OR EXISTS (SELECT 1 FROM pecas_veiculo p
                            JOIN movimentacoes_estoque m ON m.origem = 'preparacao' AND m.documento_id = p.id
                           WHERE p.veiculo_id = %(v)s AND m.estorno_de IS NULL
                             AND NOT EXISTS (SELECT 1 FROM movimentacoes_estoque e WHERE e.estorno_de = m.id))
               AS tem""",
        {"v": veiculo_id},
    ).fetchone()["tem"]


def inserir_peca(conn: psycopg.Connection, dados: dict, usuario_email: str) -> int:
    return _base.inserir(conn, "pecas_veiculo", dados, usuario_email)


def obter_peca(conn: psycopg.Connection, id_: int) -> dict | None:
    return conn.execute("SELECT * FROM pecas_veiculo WHERE id = %s", (id_,)).fetchone()


def listar_pecas(conn: psycopg.Connection, veiculo_id: int) -> list[dict]:
    """Peças aplicadas, com o custo da saída e se já foram devolvidas (estorno)."""
    return conn.execute(
        """SELECT p.*, a.codigo, a.nome, m.custo_unitario, m.custo_total,
                  EXISTS (SELECT 1 FROM movimentacoes_estoque e WHERE e.estorno_de = m.id) AS devolvida
             FROM pecas_veiculo p
             JOIN acessorios a ON a.id = p.acessorio_id
             JOIN movimentacoes_estoque m ON m.origem = 'preparacao' AND m.documento_id = p.id
                                         AND m.estorno_de IS NULL
            WHERE p.veiculo_id = %s ORDER BY p.data_operacao, p.id""",
        (veiculo_id,),
    ).fetchall()


def veiculos_em_preparacao(conn: psycopg.Connection, status: str | None, busca: str | None) -> list[dict]:
    return conn.execute(
        """SELECT v.id, v.placa, v.status, v.ano_modelo, v.preco_venda, ma.nome AS marca, mo.nome AS modelo,
                  e.custo_aquisicao, e.custo_servicos, e.custo_pecas, e.custo_acumulado, e.data_entrada,
                  current_date - e.data_entrada AS dias_em_estoque,
                  (SELECT count(*) FROM servicos_preparacao s
                    WHERE s.veiculo_id = v.id AND s.status IN ('a_fazer', 'em_andamento'))::integer AS servicos_abertos
             FROM veiculos v
             JOIN modelos mo ON mo.id = v.modelo_id
             JOIN marcas ma ON ma.id = mo.marca_id
             JOIN vw_estoque_veiculos e ON e.veiculo_id = v.id
            WHERE v.ativo AND v.status = ANY(%(status)s)
              AND (%(busca)s::text IS NULL OR concat_ws(' ', v.placa, ma.nome, mo.nome) ILIKE '%%' || %(busca)s || '%%')
            ORDER BY e.data_entrada NULLS LAST, v.placa""",
        {"status": [status] if status else ["em_preparacao", "disponivel"],
         "busca": (busca or "").strip() or None},
    ).fetchall()
