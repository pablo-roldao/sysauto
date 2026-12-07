"""Agregação do fluxo de caixa (pura, sem banco)."""

from datetime import date
from decimal import Decimal

import pytest

from services.erros import RegraNegocioError
from services.fluxo_caixa import Lancamento, agrupar, chave_periodo

D = Decimal


def test_agrupa_por_dia_com_saldo_acumulado():
    linhas = agrupar([Lancamento(date(2026, 1, 2), D(100), D(0)), Lancamento(date(2026, 1, 1), D(0), D(30))],
                     "dia", D(50))
    assert [(l["periodo"], l["liquido"], l["saldo"]) for l in linhas] == [
        (date(2026, 1, 1), D(-30), D(20)), (date(2026, 1, 2), D(100), D(120))]


def test_agrupa_por_mes_somando_os_dias():
    linhas = agrupar([Lancamento(date(2026, 1, 5), D(10), D(1)), Lancamento(date(2026, 1, 20), D(5), D(2)),
                      Lancamento(date(2026, 2, 1), D(0), D(7))], "mes", D(0))
    assert [(l["periodo"], l["entradas"], l["saidas"], l["saldo"]) for l in linhas] == [
        (date(2026, 1, 1), D(15), D(3), D(12)), (date(2026, 2, 1), D(0), D(7), D(5))]


def test_sem_lancamentos():
    assert agrupar([], "dia", D(10)) == []


def test_agrupamento_invalido():
    assert chave_periodo(date(2026, 3, 9), "mes") == date(2026, 3, 1)
    with pytest.raises(RegraNegocioError):
        chave_periodo(date(2026, 3, 9), "ano")
