"""Fluxo de caixa (RN-28): realizado (movimentações) e previsto (títulos em aberto), por dia
ou por mês, com saldo acumulado. A agregação é pura (`agrupar`); o SQL só soma por dia."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from core.db import transacao
from repositories import financeiro as repo
from services.erros import RegraNegocioError

AGRUPAMENTOS = {"dia": "Dia", "mes": "Mês"}


@dataclass(frozen=True)
class Lancamento:
    dia: date
    entradas: Decimal
    saidas: Decimal


def chave_periodo(dia: date, agrupamento: str) -> date:
    """Período ao qual o dia pertence: o próprio dia, ou o 1º do mês."""
    if agrupamento == "dia":
        return dia
    if agrupamento == "mes":
        return dia.replace(day=1)
    raise RegraNegocioError("Agrupamento inválido: use dia ou mês.")


def agrupar(lancamentos: Iterable[Lancamento], agrupamento: str, saldo_inicial: Decimal) -> list[dict]:
    """Soma entradas e saídas por período (em ordem) e acumula o saldo a partir de `saldo_inicial`."""
    periodos: dict[date, list[Decimal]] = {}
    for l in lancamentos:
        soma = periodos.setdefault(chave_periodo(l.dia, agrupamento), [Decimal(0), Decimal(0)])
        soma[0] += l.entradas
        soma[1] += l.saidas
    saldo = saldo_inicial
    linhas = []
    for periodo in sorted(periodos):
        entradas, saidas = periodos[periodo]
        saldo += entradas - saidas
        linhas.append({"periodo": periodo, "entradas": entradas, "saidas": saidas,
                       "liquido": entradas - saidas, "saldo": saldo})
    return linhas


def _resumo(linhas: list[dict], saldo_inicial: Decimal) -> dict:
    entradas = sum((l["entradas"] for l in linhas), Decimal(0))
    saidas = sum((l["saidas"] for l in linhas), Decimal(0))
    return {"saldo_inicial": saldo_inicial, "entradas": entradas, "saidas": saidas,
            "saldo_final": saldo_inicial + entradas - saidas, "linhas": linhas}


def realizado(inicio: date, fim: date, agrupamento: str = "dia", conta_id: int | None = None) -> dict:
    """Movimentações do período; saldo inicial = saldo até a véspera de `inicio`."""
    if fim < inicio:
        raise RegraNegocioError("O fim do período é anterior ao início.")
    with transacao() as conn:
        saldo_inicial = repo.saldo_ate(conn, date.fromordinal(inicio.toordinal() - 1), conta_id)
        dias = repo.movimentos_por_dia(conn, inicio, fim, conta_id)
    lancamentos = [Lancamento(d["dia"], d["entradas"], d["saidas"]) for d in dias]
    return _resumo(agrupar(lancamentos, agrupamento, saldo_inicial), saldo_inicial)


def previsto(ate: date, agrupamento: str = "dia", hoje: date | None = None) -> dict:
    """Saldo atual de todas as contas + títulos em aberto até `ate` (a receber +, a pagar −).
    Títulos vencidos entram na data de hoje (ainda não pagos, a expectativa é imediata)."""
    hoje = hoje or date.today()
    if ate < hoje:
        raise RegraNegocioError("O previsto olha para frente: escolha uma data a partir de hoje.")
    with transacao() as conn:
        saldo_inicial = repo.saldo_ate(conn, hoje, None)
        titulos = repo.titulos_abertos_ate(conn, ate)
    lancamentos = []
    vencidos = Decimal(0)
    for t in titulos:
        dia = max(t["vencimento"], hoje)
        if t["vencimento"] < hoje:
            vencidos += t["saldo"] if t["tipo"] == "receber" else -t["saldo"]
        entrada = t["saldo"] if t["tipo"] == "receber" else Decimal(0)
        saida = t["saldo"] if t["tipo"] == "pagar" else Decimal(0)
        lancamentos.append(Lancamento(dia, entrada, saida))
    return {**_resumo(agrupar(lancamentos, agrupamento, saldo_inicial), saldo_inicial), "vencidos": vencidos}
