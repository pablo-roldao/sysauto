"""Regras puras de vendas: fechamento dos pagamentos, troca com excedente, retorno e recibo."""

from datetime import date
from decimal import Decimal

import pytest

from services import recibo
from services.erros import RegraNegocioError
from services.vendas import resumo_valores, retorno_financiamento, validar_itens, validar_pagamentos

D = Decimal


def itens(*precos):
    return [{"quantidade": 1, "preco_unitario": D(p)} for p in precos]


@pytest.mark.parametrize("pagamentos, falta, devolucao, fecha", [
    ([("pix", "50000")], D("0"), D("0"), True),
    ([("pix", "49000")], D("1000"), D("0"), False),
    ([("pix", "51000")], D("-1000"), D("1000"), False),          # excedente sem troca
    ([("troca", "55000")], D("-5000"), D("5000"), True),         # troca maior que o total: devolução
    ([("pix", "10000"), ("troca", "45000")], D("-5000"), D("5000"), True),
    ([("pix", "20000"), ("troca", "1000")], D("29000"), D("0"), False),
])
def test_resumo_valores(pagamentos, falta, devolucao, fecha):
    r = resumo_valores(itens("50000"), [{"forma": f, "valor": D(v)} for f, v in pagamentos])
    assert (r["falta"], r["devolucao"], r["fecha"]) == (falta, devolucao, fecha)


def test_total_com_acessorios():
    r = resumo_valores([{"quantidade": 3, "preco_unitario": D("99.90")}], [])
    assert r["total"] == D("299.70")


def test_retorno_financiamento_arredonda_centavos():
    assert retorno_financiamento(D("33333.33"), D("1.5")) == D("500.00")
    assert retorno_financiamento(D("1000"), D("0")) == D("0.00")


@pytest.mark.parametrize("linha, erro", [
    ({"forma": "pix", "valor": "100"}, "conta financeira"),
    ({"forma": "cartao", "valor": "100", "parcelas": 13, "primeiro_vencimento": date(2027, 1, 1)}, "no máximo 12"),
    ({"forma": "parcelado", "valor": "100", "parcelas": 2}, "1º vencimento"),
    ({"forma": "financiamento", "valor": "100", "primeiro_vencimento": date(2027, 1, 1)}, "financeira"),
    ({"forma": "financiamento", "valor": "100", "fornecedor_id": 1, "percentual_retorno": "120",
      "primeiro_vencimento": date(2027, 1, 1)}, "entre 0 e 100"),
    ({"forma": "troca", "valor": "100"}, "veículo recebido"),
    ({"forma": "pix", "valor": "0", "conta_financeira_id": 1}, "maior que zero"),
])
def test_validar_pagamentos(linha, erro):
    with pytest.raises(RegraNegocioError, match=erro):
        validar_pagamentos([linha])


def test_validar_itens_ignora_linhas_vazias_e_exige_item():
    assert validar_itens([{"veiculo_id": None, "preco_unitario": None}]) == []
    with pytest.raises(RegraNegocioError, match="veículo ou o acessório"):
        validar_itens([{"preco_unitario": "10"}])


def test_recibo_escapa_html():
    dados = {
        "venda": {"id": 7, "data_venda": date(2027, 3, 1), "vendedor": "Ana", "total": D("150.00")},
        "cliente": {"nome": "<script>x</script>", "documento": "111.444.777-35"},
        "itens": [{"veiculo_id": None, "codigo": "TAP-01", "acessorio": "Tapete", "quantidade": 1,
                   "preco_unitario": D("150.00")}],
        "pagamentos": [{"forma": "pix", "valor": D("150.00"), "sinal": False, "conta": "Caixa"}],
    }
    html = recibo.gerar_html(dados)
    assert "<script>x" not in html and "&lt;script&gt;" in html
    assert "R$ 150,00" in html and "nº 7" in html
