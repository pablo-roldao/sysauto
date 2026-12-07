"""SQL do livro-razão de estoque (veículos e acessórios). Só INSERT: o banco bloqueia
UPDATE/DELETE e garante o saldo (trigger checar_saldo_estoque)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import psycopg


def inserir(conn: psycopg.Connection, *, tipo: str, quantidade: int, custo_unitario: Decimal, origem: str,
            documento_id: int, descricao: str, data_operacao: date, usuario_email: str,
            veiculo_id: int | None = None, acessorio_id: int | None = None,
            estorno_de: int | None = None) -> int:
    return conn.execute(
        """INSERT INTO movimentacoes_estoque
               (tipo, veiculo_id, acessorio_id, quantidade, custo_unitario, origem, documento_id,
                descricao, estorno_de, data_operacao, usuario_email)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
        (tipo, veiculo_id, acessorio_id, quantidade, custo_unitario, origem, documento_id,
         descricao, estorno_de, data_operacao, usuario_email),
    ).fetchone()["id"]


def obter(conn: psycopg.Connection, id_: int) -> dict | None:
    return conn.execute("SELECT * FROM movimentacoes_estoque WHERE id = %s", (id_,)).fetchone()


def nao_estornadas_do_documento(conn: psycopg.Connection, origem: str, documento_id: int) -> list[dict]:
    return conn.execute(
        """SELECT m.* FROM movimentacoes_estoque m
            WHERE m.origem = %s AND m.documento_id = %s AND m.estorno_de IS NULL
              AND NOT EXISTS (SELECT 1 FROM movimentacoes_estoque e WHERE e.estorno_de = m.id)
            ORDER BY m.id""",
        (origem, documento_id),
    ).fetchall()


def do_documento(conn: psycopg.Connection, origem: str, documento_id: int) -> list[dict]:
    return conn.execute(
        """SELECT m.*, v.placa, a.codigo AS acessorio_codigo, a.nome AS acessorio_nome
             FROM movimentacoes_estoque m
             LEFT JOIN veiculos v ON v.id = m.veiculo_id
             LEFT JOIN acessorios a ON a.id = m.acessorio_id
            WHERE m.origem = %s AND m.documento_id = %s ORDER BY m.id""",
        (origem, documento_id),
    ).fetchall()


def do_acessorio(conn: psycopg.Connection, acessorio_id: int) -> list[dict]:
    return conn.execute(
        """SELECT * FROM movimentacoes_estoque WHERE acessorio_id = %s
            ORDER BY data_operacao DESC, id DESC""",
        (acessorio_id,),
    ).fetchall()


def do_veiculo(conn: psycopg.Connection, veiculo_id: int) -> list[dict]:
    return conn.execute(
        "SELECT * FROM movimentacoes_estoque WHERE veiculo_id = %s ORDER BY data_operacao, id",
        (veiculo_id,),
    ).fetchall()


def listar_acessorios(conn: psycopg.Connection, busca: str | None, incluir_inativos: bool,
                      abaixo_minimo: bool = False) -> list[dict]:
    return conn.execute(
        """SELECT a.*, s.saldo, s.custo_medio, s.valor_estoque, s.abaixo_minimo
             FROM acessorios a JOIN vw_saldo_acessorios s ON s.acessorio_id = a.id
            WHERE (%(inativos)s OR a.ativo)
              AND (NOT %(abaixo)s OR s.abaixo_minimo)
              AND (%(busca)s::text IS NULL OR concat_ws(' ', a.codigo, a.nome, a.descricao) ILIKE '%%' || %(busca)s || '%%')
            ORDER BY a.nome""",
        {"inativos": incluir_inativos, "abaixo": abaixo_minimo, "busca": (busca or "").strip() or None},
    ).fetchall()


def saldo_acessorio(conn: psycopg.Connection, acessorio_id: int) -> dict:
    return conn.execute("SELECT * FROM vw_saldo_acessorios WHERE acessorio_id = %s", (acessorio_id,)).fetchone()


def estoque_veiculo(conn: psycopg.Connection, veiculo_id: int) -> dict:
    return conn.execute("SELECT * FROM vw_estoque_veiculos WHERE veiculo_id = %s", (veiculo_id,)).fetchone()
