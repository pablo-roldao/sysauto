"""Livro-razão de estoque (RN-12, RN-15, RN-16). Saldo e custo médio vêm das movimentações;
o banco recusa saldo negativo de acessório e veículo com saldo fora de 0/1."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import psycopg

from core.db import transacao
from repositories import cadastros
from repositories import estoque as repo
from services import validacoes as v
from services._comum import data_operacao, erros_do_banco, exigir_usuario
from services.erros import RegraNegocioError

ORIGENS = {"compra_veiculo": "Compra de veículo", "compra_acessorio": "Compra de acessórios",
           "ajuste": "Ajuste de inventário", "preparacao": "Preparação de veículo", "venda": "Venda",
           "troca": "Troca na venda"}


def _entrada(conn: psycopg.Connection, **kwargs) -> int:
    return repo.inserir(conn, tipo="entrada", **kwargs)


def _saida_acessorio(conn: psycopg.Connection, acessorio_id: int, quantidade: int, *, origem: str,
                     documento_id: int | None, descricao: str, data: date, usuario: str) -> int:
    """Saída pelo custo médio do momento. A trava da linha do acessório vem antes da leitura
    do custo médio, para duas saídas simultâneas não usarem o mesmo saldo."""
    travado = conn.execute("SELECT id FROM acessorios WHERE id = %s FOR UPDATE", (acessorio_id,)).fetchone()
    if travado is None:
        raise RegraNegocioError("Acessório não encontrado.")
    saldo = repo.saldo_acessorio(conn, acessorio_id)
    custo = saldo["custo_medio"] or Decimal("0")
    return repo.inserir(conn, tipo="saida", acessorio_id=acessorio_id, quantidade=quantidade,
                        custo_unitario=custo, origem=origem, documento_id=documento_id, descricao=descricao,
                        data_operacao=data, usuario_email=usuario)


def _saida_veiculo(conn: psycopg.Connection, veiculo_id: int, custo: Decimal, *, origem: str, documento_id: int,
                   descricao: str, data: date, usuario: str) -> int:
    """Saída do veículo (único) pelo custo informado; o banco recusa saída sem entrada."""
    return repo.inserir(conn, tipo="saida", veiculo_id=veiculo_id, quantidade=1, custo_unitario=custo,
                        origem=origem, documento_id=documento_id, descricao=descricao, data_operacao=data,
                        usuario_email=usuario)


def _estornar(conn: psycopg.Connection, movimento: dict, motivo: str, data: date, usuario: str) -> int:
    """Lançamento contrário com o mesmo custo, referenciando o original (nunca UPDATE/DELETE)."""
    return repo.inserir(
        conn,
        tipo="saida" if movimento["tipo"] == "entrada" else "entrada",
        veiculo_id=movimento["veiculo_id"], acessorio_id=movimento["acessorio_id"],
        quantidade=movimento["quantidade"], custo_unitario=movimento["custo_unitario"],
        origem=movimento["origem"], documento_id=movimento["documento_id"],
        descricao=f"Estorno: {movimento['descricao']} ({motivo})", estorno_de=movimento["id"],
        data_operacao=data, usuario_email=usuario,
    )


def _estornar_documento(conn: psycopg.Connection, origem: str, documento_id: int, motivo: str,
                        data: date, usuario: str) -> list[dict]:
    movimentos = repo.nao_estornadas_do_documento(conn, origem, documento_id)
    for movimento in movimentos:
        _estornar(conn, movimento, motivo, data, usuario)
    return movimentos


def ajustar_acessorio(acessorio_id: int, quantidade: int | str, motivo: str, usuario_email: str,
                      custo_unitario: Decimal | str | None = None, data: date | str | None = None) -> int:
    """Ajuste de inventário: quantidade positiva = sobra (entrada), negativa = perda/avaria (saída).
    A entrada usa o custo informado ou, se vazio, o custo médio atual."""
    usuario = exigir_usuario(usuario_email)
    motivo = v.texto_obrigatorio(motivo, "Motivo do ajuste")
    try:
        qtd = int(quantidade)
    except (TypeError, ValueError):
        raise RegraNegocioError("Quantidade do ajuste deve ser um número inteiro.") from None
    if qtd == 0:
        raise RegraNegocioError("Quantidade do ajuste não pode ser zero.")
    dia = data_operacao(data)
    with erros_do_banco(), transacao() as conn:
        acessorio = cadastros.obter(conn, "acessorios", acessorio_id)
        if acessorio is None:
            raise RegraNegocioError("Acessório não encontrado.")
        descricao = f"Ajuste de inventário: {motivo}"
        if qtd < 0:
            return _saida_acessorio(conn, acessorio_id, -qtd, origem="ajuste", documento_id=None,
                                    descricao=descricao, data=dia, usuario=usuario)
        if custo_unitario in (None, ""):
            custo = repo.saldo_acessorio(conn, acessorio_id)["custo_medio"]
            if custo is None:
                raise RegraNegocioError("Sem saldo para calcular o custo médio: informe o custo unitário.")
        else:
            custo = v.preco(custo_unitario)
        return _entrada(conn, acessorio_id=acessorio_id, quantidade=qtd, custo_unitario=custo, origem="ajuste",
                        documento_id=None, descricao=descricao, data_operacao=dia, usuario_email=usuario)


def saldos_acessorios() -> dict[int, dict]:
    with transacao() as conn:
        return {r["acessorio_id"]: r for r in conn.execute("SELECT * FROM vw_saldo_acessorios").fetchall()}


def saldo_acessorio(acessorio_id: int) -> dict:
    with transacao() as conn:
        return repo.saldo_acessorio(conn, acessorio_id)


def movimentacoes_acessorio(acessorio_id: int) -> list[dict]:
    with transacao() as conn:
        return repo.do_acessorio(conn, acessorio_id)


def movimentacoes_veiculo(veiculo_id: int) -> list[dict]:
    with transacao() as conn:
        return repo.do_veiculo(conn, veiculo_id)
