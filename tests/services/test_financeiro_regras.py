"""Regras puras do financeiro: parcelamento e vencimentos."""

from datetime import date
from decimal import Decimal

import pytest

from services.erros import RegraNegocioError
from services.financeiro import dividir_parcelas, somar_meses


@pytest.mark.parametrize("valor, n, esperado", [
    ("100.00", 1, ["100.00"]),
    ("100.00", 3, ["33.33", "33.33", "33.34"]),
    ("0.05", 2, ["0.02", "0.03"]),
    ("1000.00", 4, ["250.00"] * 4),
])
def test_dividir_parcelas_soma_exata(valor, n, esperado):
    parcelas = dividir_parcelas(Decimal(valor), n)
    assert parcelas == [Decimal(e) for e in esperado]
    assert sum(parcelas) == Decimal(valor)


def test_dividir_parcelas_invalido():
    with pytest.raises(RegraNegocioError):
        dividir_parcelas(Decimal("10"), 0)


@pytest.mark.parametrize("inicio, meses, esperado", [
    (date(2027, 1, 31), 1, date(2027, 2, 28)),
    (date(2028, 1, 31), 1, date(2028, 2, 29)),
    (date(2027, 11, 15), 3, date(2028, 2, 15)),
    (date(2027, 3, 31), 0, date(2027, 3, 31)),
    (date(2027, 12, 31), 12, date(2028, 12, 31)),
])
def test_somar_meses_limita_ao_fim_do_mes(inicio, meses, esperado):
    assert somar_meses(inicio, meses) == esperado
