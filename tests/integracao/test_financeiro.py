"""Financeiro (RN-25 a 28): aporte e transferência, baixas parciais com estorno, despesas
gerais, bloqueio de cancelamento com título baixado e fluxo de caixa."""

from datetime import timedelta
from decimal import Decimal

import psycopg
import pytest

from services import compras, despesas, financeiro, fluxo_caixa, vendas
from services.erros import RegraNegocioError
from tests.integracao.conftest import USUARIO
from tests.integracao.test_compras import HOJE, ONTEM, base, compra_veiculo, saldo_conta  # noqa: F401
from tests.integracao.test_vendas import loja, orcamento  # noqa: F401


def titulo_pagar(id_):
    return next(t for t in financeiro.listar_contas_pagar() if t["id"] == id_)


def titulo_receber(id_):
    return next(t for t in financeiro.listar_contas_receber() if t["id"] == id_)


@pytest.fixture
def compra_parcelada(base):
    """Compra de 30.000 em 3 parcelas mensais (contas a pagar ao vendedor)."""
    id_ = compra_veiculo(base, valor="30000", pagamentos=[
        {"forma": "parcelado", "valor": "30000", "parcelas": 3, "primeiro_vencimento": HOJE + timedelta(days=30)}])
    compras.aprovar(id_, USUARIO)
    return {**base, "compra": id_, "titulos": [t["id"] for t in financeiro.listar_contas_pagar()]}


# ---------------------------------------------------------------- aporte e transferência (RN-25)


def test_aporte_e_transferencia_movem_saldos(conn, base):
    aporte = financeiro.registrar_aporte(base["banco"], "100000", "Saldo inicial", USUARIO, ONTEM)
    financeiro.transferir(base["banco"], base["caixa"], "2500", None, USUARIO)
    assert saldo_conta(conn, base["banco"]) == Decimal("97500.00")
    assert saldo_conta(conn, base["caixa"]) == Decimal("2500.00")
    [primeira, *_] = financeiro.extrato(base["banco"])
    assert (primeira["origem"], primeira["documento_id"], primeira["data_operacao"]) == ("aporte", aporte, ONTEM)
    assert [m["saldo_corrido"] for m in financeiro.extrato(base["banco"])] == [Decimal("100000"), Decimal("97500")]


def test_transferencia_para_a_mesma_conta_e_recusada(base):
    with pytest.raises(RegraNegocioError, match="diferentes"):
        financeiro.transferir(base["caixa"], base["caixa"], "10", None, USUARIO)
    with pytest.raises(RegraNegocioError, match="maior que zero"):
        financeiro.registrar_aporte(base["caixa"], "0", None, USUARIO)


def test_estorno_de_transferencia_devolve_saldos(conn, base):
    financeiro.registrar_aporte(base["banco"], "1000", None, USUARIO)
    id_ = financeiro.transferir(base["banco"], base["caixa"], "400", None, USUARIO)
    financeiro.estornar_operacao(id_, "Lançado errado", USUARIO)
    assert (saldo_conta(conn, base["banco"]), saldo_conta(conn, base["caixa"])) == (Decimal("1000.00"), 0)
    with pytest.raises(RegraNegocioError, match="já foi estornada"):
        financeiro.estornar_operacao(id_, "de novo", USUARIO)


# ---------------------------------------------------------------- baixas (RN-26)


def test_baixa_parcial_e_total(conn, compra_parcelada):
    b = compra_parcelada
    financeiro.registrar_aporte(b["banco"], "50000", None, USUARIO, ONTEM)
    primeiro = b["titulos"][0]
    financeiro.baixar_conta_pagar(primeiro, "4000", b["banco"], USUARIO)
    t = titulo_pagar(primeiro)
    assert (t["valor_pago"], t["saldo"], t["status"], t["ultima_baixa"]) == (
        Decimal("4000.00"), Decimal("6000.00"), "aberta", HOJE)
    financeiro.baixar_conta_pagar(primeiro, "6000", b["banco"], USUARIO)
    assert titulo_pagar(primeiro)["status"] == "quitada"
    assert saldo_conta(conn, b["banco"]) == Decimal("40000.00")
    movimentos = financeiro.extrato(b["banco"])
    assert [m["origem"] for m in movimentos] == ["aporte", "baixa_pagar", "baixa_pagar"]


def test_baixa_acima_do_saldo_ou_em_titulo_quitado(compra_parcelada):
    b = compra_parcelada
    with pytest.raises(RegraNegocioError, match="passa do saldo"):
        financeiro.baixar_conta_pagar(b["titulos"][0], "10000.01", b["caixa"], USUARIO)
    financeiro.baixar_conta_pagar(b["titulos"][0], "10000", b["caixa"], USUARIO)
    with pytest.raises(RegraNegocioError, match="quitado"):
        financeiro.baixar_conta_pagar(b["titulos"][0], "1", b["caixa"], USUARIO)
    with pytest.raises(RegraNegocioError, match="anterior"):
        financeiro.baixar_conta_pagar(b["titulos"][1], "1", b["caixa"], USUARIO, ONTEM - timedelta(days=1))


def test_baixa_em_titulo_estornado_e_recusada(compra_parcelada):
    b = compra_parcelada
    compras.cancelar(b["compra"], "Desistência", USUARIO)
    with pytest.raises(RegraNegocioError, match="estornado"):
        financeiro.baixar_conta_pagar(b["titulos"][0], "100", b["caixa"], USUARIO)


def test_estorno_de_baixa_reabre_o_titulo(conn, compra_parcelada):
    b = compra_parcelada
    baixa = financeiro.baixar_conta_pagar(b["titulos"][0], "10000", b["caixa"], USUARIO)
    financeiro.estornar_baixa(baixa, "Pagamento devolvido pelo banco", USUARIO)
    t = titulo_pagar(b["titulos"][0])
    assert (t["valor_pago"], t["status"], t["ultima_baixa"]) == (0, "aberta", None)
    assert saldo_conta(conn, b["caixa"]) == 0
    with pytest.raises(RegraNegocioError, match="já foi estornada"):
        financeiro.estornar_baixa(baixa, "de novo", USUARIO)
    estorno = [x for x in financeiro.baixas_do_titulo("pagar", b["titulos"][0]) if x["estorno_de"]][0]
    with pytest.raises(RegraNegocioError, match="já é um estorno"):
        financeiro.estornar_baixa(estorno["id"], "x", USUARIO)


def test_baixas_sao_imutaveis(conn, compra_parcelada):
    b = compra_parcelada
    baixa = financeiro.baixar_conta_pagar(b["titulos"][0], "100", b["caixa"], USUARIO)
    with pytest.raises(psycopg.Error):
        conn.execute("UPDATE baixas SET valor = 1 WHERE id = %s", (baixa,))
    conn.rollback()


def test_titulo_vencido(conn, base):
    id_ = compra_veiculo(base, data=HOJE - timedelta(days=40), pagamentos=[
        {"forma": "parcelado", "valor": "50000", "parcelas": 1, "primeiro_vencimento": HOJE - timedelta(days=10)}])
    compras.aprovar(id_, USUARIO)
    [t] = financeiro.listar_contas_pagar(status="vencida")
    assert t["saldo"] == Decimal("50000.00")
    assert financeiro.listar_contas_pagar(vence_ate=HOJE - timedelta(days=11)) == []


# ---------------------------------------------------------------- cancelamento bloqueado com baixa


def test_cancelar_compra_com_parcela_paga_e_bloqueado(compra_parcelada):
    b = compra_parcelada
    financeiro.baixar_conta_pagar(b["titulos"][0], "10000", b["caixa"], USUARIO)
    with pytest.raises(RegraNegocioError, match="já pago"):
        compras.cancelar(b["compra"], "Desistência", USUARIO)


def test_cancelar_venda_com_parcela_recebida_e_bloqueado(loja):
    id_ = orcamento(loja, pagamentos=[
        {"forma": "parcelado", "valor": "60000", "parcelas": 3, "primeiro_vencimento": HOJE + timedelta(days=30)}])
    vendas.aprovar(id_, USUARIO)
    primeira = vendas.detalhe(id_)["contas_receber"][0]
    financeiro.baixar_conta_receber(primeira["id"], "20000", loja["banco"], USUARIO)
    assert titulo_receber(primeira["id"])["status"] == "quitada"
    with pytest.raises(RegraNegocioError, match="já recebido"):
        vendas.cancelar(id_, "Desistência", USUARIO)


# ---------------------------------------------------------------- despesas (RN-27)


def despesa(base, **kw):
    dados = {"categoria": "aluguel", "descricao": "Aluguel da loja", "favorecido": "Imobiliária Sol",
             "valor": "3000", **kw}
    return despesas.criar(dados, USUARIO)


def test_despesa_parcelada_gera_titulos(base):
    id_ = despesa(base, valor="1000", parcelas=3, primeiro_vencimento=HOJE + timedelta(days=5))
    titulos = despesas.detalhe(id_)["titulos"]
    assert [t["valor"] for t in titulos] == [Decimal("333.33"), Decimal("333.33"), Decimal("333.34")]
    assert {t["origem"] for t in titulos} == {"despesa"}
    assert despesas.detalhe(id_)["despesa"]["situacao"] == "aberta"


def test_despesa_ja_paga_quita_e_sai_do_caixa(conn, base):
    id_ = despesa(base, ja_paga=True, conta_financeira_id=base["caixa"], data_operacao=ONTEM)
    [t] = despesas.detalhe(id_)["titulos"]
    assert (t["status"], t["ultima_baixa"]) == ("quitada", ONTEM)
    assert saldo_conta(conn, base["caixa"]) == Decimal("-3000.00")
    assert despesas.detalhe(id_)["despesa"]["situacao"] == "quitada"


def test_despesa_sem_favorecido_nem_fornecedor(base):
    with pytest.raises(RegraNegocioError, match="favorecido"):
        despesa(base, favorecido="")
    id_ = despesa(base, favorecido="", fornecedor_id=base["loja"])
    assert despesas.detalhe(id_)["despesa"]["favorecido"] == "Auto Peças Ltda"


def test_cancelar_despesa(base):
    id_ = despesa(base)
    despesas.cancelar(id_, "Lançada em duplicidade", USUARIO)
    assert despesas.detalhe(id_)["despesa"]["situacao"] == "cancelada"
    assert {t["status"] for t in despesas.detalhe(id_)["titulos"]} == {"estornada"}

    paga = despesa(base, ja_paga=True, conta_financeira_id=base["caixa"])
    with pytest.raises(RegraNegocioError, match="já pago"):
        despesas.cancelar(paga, "Erro", USUARIO)


# ---------------------------------------------------------------- fluxo de caixa (RN-28)


def test_fluxo_realizado_com_saldo_acumulado(base):
    financeiro.registrar_aporte(base["caixa"], "1000", None, USUARIO, HOJE - timedelta(days=10))
    financeiro.registrar_aporte(base["caixa"], "500", None, USUARIO, HOJE - timedelta(days=3))
    despesa(base, valor="200", ja_paga=True, conta_financeira_id=base["caixa"], data_operacao=HOJE - timedelta(days=3))
    fluxo = fluxo_caixa.realizado(HOJE - timedelta(days=5), HOJE, "dia")
    assert fluxo["saldo_inicial"] == Decimal("1000")
    [linha] = fluxo["linhas"]
    assert (linha["entradas"], linha["saidas"], linha["saldo"]) == (Decimal("500"), Decimal("200"), Decimal("1300"))
    assert fluxo["saldo_final"] == Decimal("1300")


def test_fluxo_consolidado_anula_transferencias(base):
    financeiro.registrar_aporte(base["banco"], "1000", None, USUARIO)
    financeiro.transferir(base["banco"], base["caixa"], "300", None, USUARIO)
    todas = fluxo_caixa.realizado(HOJE, HOJE)
    caixa = fluxo_caixa.realizado(HOJE, HOJE, conta_id=base["caixa"])
    assert todas["saldo_final"] == Decimal("1000")
    assert (caixa["entradas"], caixa["saldo_final"]) == (Decimal("300"), Decimal("300"))


def test_fluxo_previsto_soma_titulos_e_vencidos(loja):
    vencida = compra_veiculo(loja, valor="1000", placa="ZZZ9Z99", chassi="9BWZZZ377VT009999", data=HOJE - timedelta(days=40),
                             pagamentos=[{"forma": "parcelado", "valor": "1000", "parcelas": 1,
                                          "primeiro_vencimento": HOJE - timedelta(days=5)}])
    compras.aprovar(vencida, USUARIO)
    id_ = orcamento(loja, pagamentos=[
        {"forma": "parcelado", "valor": "60000", "parcelas": 2, "primeiro_vencimento": HOJE + timedelta(days=10)}])
    vendas.aprovar(id_, USUARIO)
    saldo_hoje = fluxo_caixa.realizado(HOJE - timedelta(days=60), HOJE)["saldo_final"]

    fluxo = fluxo_caixa.previsto(HOJE + timedelta(days=20), "dia")
    assert fluxo["saldo_inicial"] == saldo_hoje
    assert fluxo["vencidos"] == Decimal("-1000")
    assert [(l["periodo"], l["entradas"], l["saidas"]) for l in fluxo["linhas"]] == [
        (HOJE, 0, Decimal("1000.00")), (HOJE + timedelta(days=10), Decimal("30000.00"), 0)]
    assert fluxo["saldo_final"] == saldo_hoje + Decimal("29000")
