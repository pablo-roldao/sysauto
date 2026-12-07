from datetime import date
from decimal import Decimal

import pytest

from services import validacoes as v
from services.erros import RegraNegocioError


@pytest.mark.parametrize("entrada", ["529.982.247-25", "52998224725", "111.444.777-35"])
def test_cpf_valido(entrada):
    assert v.cpf(entrada) == v.so_digitos(entrada)


@pytest.mark.parametrize("entrada", ["529.982.247-26", "111.111.111-11", "123", "", None])
def test_cpf_invalido(entrada):
    with pytest.raises(RegraNegocioError):
        v.cpf(entrada)


@pytest.mark.parametrize("entrada", ["11.222.333/0001-81", "11222333000181", "45.723.174/0001-10"])
def test_cnpj_valido(entrada):
    assert v.cnpj(entrada) == v.so_digitos(entrada)


@pytest.mark.parametrize("entrada", ["11.222.333/0001-80", "00.000.000/0000-00", "1122233300018"])
def test_cnpj_invalido(entrada):
    with pytest.raises(RegraNegocioError):
        v.cnpj(entrada)


def test_documento_conforme_tipo_pessoa():
    assert v.documento("PF", "529.982.247-25") == "52998224725"
    assert v.documento("PJ", "11.222.333/0001-81") == "11222333000181"
    with pytest.raises(RegraNegocioError):
        v.documento("PJ", "529.982.247-25")


@pytest.mark.parametrize("entrada,esperado", [
    ("abc-1234", "ABC1234"),   # antiga
    ("ABC1234", "ABC1234"),
    ("abc1d23", "ABC1D23"),    # Mercosul
    (" BRA 2E19 ", "BRA2E19"),
])
def test_placa_valida(entrada, esperado):
    assert v.placa(entrada) == esperado


@pytest.mark.parametrize("entrada", ["AB1234", "ABCD123", "ABC12D3", "1BC1234", "ABC-12345", ""])
def test_placa_invalida(entrada):
    with pytest.raises(RegraNegocioError):
        v.placa(entrada)


def test_chassi_valido_normaliza():
    assert v.chassi("9bwzzz377vt004251") == "9BWZZZ377VT004251"


@pytest.mark.parametrize("entrada", ["9BWZZZ377VT00425", "9BWZZZ377VT0042511", "9BWZZZ377VT00425I",
                                     "9BWZZZ377VT00425O", "9BWZZZ377VT00425Q", "9BWZZZ377VT0042-1"])
def test_chassi_invalido(entrada):
    with pytest.raises(RegraNegocioError):
        v.chassi(entrada)


def test_ano_fabricacao_limites():
    hoje = date(2026, 12, 6)
    assert v.ano_fabricacao(1950, hoje) == 1950
    assert v.ano_fabricacao("2027", hoje) == 2027
    for invalido in (1949, 2028, "abc", None):
        with pytest.raises(RegraNegocioError):
            v.ano_fabricacao(invalido, hoje)


def test_ano_modelo_igual_ou_seguinte():
    assert v.ano_modelo(2020, 2020) == 2020
    assert v.ano_modelo(2021, 2020) == 2021
    for invalido in (2019, 2022):
        with pytest.raises(RegraNegocioError):
            v.ano_modelo(invalido, 2020)


@pytest.mark.parametrize("entrada,esperado", [
    ("1.234,56", Decimal("1234.56")),
    ("1234,5", Decimal("1234.50")),
    ("1234.56", Decimal("1234.56")),
    ("R$ 45.900,00", Decimal("45900.00")),
    (Decimal("10"), Decimal("10.00")),
    (99, Decimal("99.00")),
])
def test_preco_valido(entrada, esperado):
    assert v.preco(entrada) == esperado


@pytest.mark.parametrize("entrada", ["0", "0,00", "-10", "abc", "", "NaN"])
def test_preco_invalido(entrada):
    with pytest.raises(RegraNegocioError):
        v.preco(entrada)


def test_estoque_minimo():
    assert v.estoque_minimo(0) == 0
    assert v.estoque_minimo("5") == 5
    assert v.estoque_minimo("") == 0
    for invalido in (-1, "1.5", "x"):
        with pytest.raises(RegraNegocioError):
            v.estoque_minimo(invalido)


def test_email_uf_renavam_km():
    assert v.email(" Fulano@Exemplo.com ") == "fulano@exemplo.com"
    assert v.email("") is None
    assert v.uf("pe") == "PE"
    assert v.renavam("123456789") == "00123456789"
    assert v.km("1000") == 1000
    for funcao, invalido in ((v.email, "sem-arroba"), (v.uf, "XX"), (v.renavam, "123"), (v.km, -5)):
        with pytest.raises(RegraNegocioError):
            funcao(invalido)
