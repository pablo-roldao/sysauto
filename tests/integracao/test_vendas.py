"""Vendas (RN-17 a 24, RN-34): orçamento e reserva, sinal, pagamento misto, troca,
aprovação numa transação e cancelamento por estorno."""

from datetime import date, timedelta
from decimal import Decimal

import pytest

from services import acessorios, compras, estoque, pessoas, preparacao, vendas
from services.erros import RegraNegocioError
from tests.integracao.conftest import USUARIO
from tests.integracao.test_compras import HOJE, ONTEM, base, compra_veiculo, saldo_conta, veiculo_da_compra  # noqa: F401

VENDEDOR_PERFIL = "vendedor@sysauto.dev"


@pytest.fixture
def loja(conn, base):
    """Dois carros disponíveis (custo 50.000 e 40.000), cliente, vendedor, financeira e tapetes."""
    carros = []
    for valor, placa, chassi in (("50000", "ABC1D23", "9BWZZZ377VT004251"), ("40000", "DEF4G56", "9BWZZZ377VT004252")):
        compra = compra_veiculo(base, valor=valor, placa=placa, chassi=chassi, data=HOJE - timedelta(days=30))
        veiculo = veiculo_da_compra(conn, compra)["id"]
        preparacao.liberar_para_venda(veiculo, USUARIO)
        carros.append(veiculo)
    tapete = acessorios.criar({"codigo": "TAP-01", "nome": "Tapete", "preco_venda": "150"}, USUARIO)
    compra = compras.registrar({
        "tipo": "acessorios", "fornecedor_id": base["loja"], "data_operacao": HOJE - timedelta(days=30),
        "itens": [{"acessorio_id": tapete, "quantidade": 5, "custo_unitario": "40"}],
        "pagamentos": [{"forma": "pix", "valor": "200", "conta_financeira_id": base["caixa"]}]}, USUARIO)
    cliente = pessoas.criar("clientes", {"tipo_pessoa": "PF", "nome": "Maria Cliente",
                                         "documento": "111.444.777-35"}, USUARIO)
    vendedor = pessoas.criar("vendedores", {"nome": "Carlos Vendas", "cpf": "390.533.447-05"}, USUARIO)
    financeira = pessoas.criar("fornecedores", {"tipo": "financeira", "tipo_pessoa": "PJ", "nome": "Banco Fin",
                                                "documento": "60.701.190/0001-04"}, USUARIO)
    for email, perfil in ((USUARIO, "admin"), (VENDEDOR_PERFIL, "vendedor")):
        conn.execute("INSERT INTO usuarios (email, nome, perfil, usuario_email) VALUES (%s, %s, %s, %s)",
                     (email, perfil, perfil, USUARIO))
    return {**base, "carros": carros, "tapete": tapete, "cliente": cliente, "vendedor_id": vendedor,
            "financeira": financeira}


def orcamento(loja, itens=None, pagamentos=None, data=HOJE, validade=7, id_=None):
    dados = {"cliente_id": loja["cliente"], "vendedor_id": loja["vendedor_id"], "data_operacao": data,
             "validade_dias": validade,
             "itens": itens if itens is not None else [{"veiculo_id": loja["carros"][0], "preco_unitario": "60000"}],
             "pagamentos": pagamentos if pagamentos is not None else
             [{"forma": "pix", "valor": "60000", "conta_financeira_id": loja["caixa"]}]}
    return vendas.salvar_orcamento(id_, dados, USUARIO)


def status_veiculo(conn, veiculo_id):
    return conn.execute("SELECT status FROM veiculos WHERE id = %s", (veiculo_id,)).fetchone()["status"]


def contar(conn, tabela, where="true"):
    return conn.execute(f"SELECT count(*) AS n FROM {tabela} WHERE {where}").fetchone()["n"]


# ---------------------------------------------------------------- orçamento e reserva (RN-18, RN-19)


def test_orcamento_reserva_e_bloqueia_outro(conn, loja):
    orcamento(loja)
    assert status_veiculo(conn, loja["carros"][0]) == "reservado"
    with pytest.raises(RegraNegocioError, match="não está disponível"):
        orcamento(loja)


def test_retirar_item_libera_o_veiculo(conn, loja):
    id_ = orcamento(loja)
    orcamento(loja, id_=id_, itens=[{"veiculo_id": loja["carros"][1], "preco_unitario": "60000"}])
    assert status_veiculo(conn, loja["carros"][0]) == "disponivel"
    assert status_veiculo(conn, loja["carros"][1]) == "reservado"


def test_orcamento_vencido_libera_e_nao_aprova(conn, loja):
    id_ = orcamento(loja, data=HOJE - timedelta(days=5), validade=3)  # retroativo, venceu há 2 dias
    assert status_veiculo(conn, loja["carros"][0]) == "disponivel"  # reservou e já liberou
    historico = conn.execute("SELECT status_novo, data_operacao FROM veiculo_status_historico WHERE veiculo_id = %s"
                             " ORDER BY id DESC LIMIT 2", (loja["carros"][0],)).fetchall()
    assert [(h["status_novo"], h["data_operacao"]) for h in historico] == [
        ("disponivel", HOJE - timedelta(days=1)), ("reservado", HOJE - timedelta(days=5))]
    assert vendas.liberar_reservas_vencidas(USUARIO) == 0
    assert vendas.detalhe(id_)["venda"]["situacao"] == "vencido"
    with pytest.raises(RegraNegocioError, match="venceu"):
        vendas.aprovar(id_, USUARIO)
    # outro orçamento reserva o carro; recusar o vencido não pode soltar essa reserva
    orcamento(loja)
    vendas.recusar(id_, "Cliente sumiu", USUARIO)
    assert status_veiculo(conn, loja["carros"][0]) == "reservado"


def test_orcamento_vencido_nao_pode_ser_editado(loja):
    id_ = orcamento(loja, data=HOJE - timedelta(days=10), validade=3)
    with pytest.raises(RegraNegocioError, match="vencido"):
        orcamento(loja, id_=id_)


# ---------------------------------------------------------------- sinal


def test_sinal_entra_no_caixa_e_conta_no_fechamento(conn, loja):
    antes = saldo_conta(conn, loja["caixa"])
    id_ = orcamento(loja, pagamentos=[{"forma": "pix", "valor": "55000", "conta_financeira_id": loja["caixa"]}])
    vendas.registrar_sinal(id_, {"forma": "dinheiro", "valor": "5000", "conta_financeira_id": loja["caixa"]},
                           USUARIO)
    assert saldo_conta(conn, loja["caixa"]) == antes + 5000
    vendas.aprovar(id_, USUARIO)
    assert saldo_conta(conn, loja["caixa"]) == antes + 60000
    with pytest.raises(RegraNegocioError, match="orçamento"):
        vendas.registrar_sinal(id_, {"forma": "pix", "valor": "1", "conta_financeira_id": loja["caixa"]}, USUARIO)


def test_recusar_devolve_sinal(conn, loja):
    id_ = orcamento(loja)
    vendas.registrar_sinal(id_, {"forma": "pix", "valor": "3000", "conta_financeira_id": loja["caixa"]}, USUARIO)
    vendas.recusar(id_, "Desistiu", USUARIO)
    assert status_veiculo(conn, loja["carros"][0]) == "disponivel"
    [devolucao] = vendas.detalhe(id_)["contas_pagar"]
    assert (devolucao["favorecido"], devolucao["valor"], devolucao["origem"]) == (
        "Maria Cliente", Decimal("3000.00"), "devolucao_venda")


def test_sinal_nao_passa_do_total(loja):
    id_ = orcamento(loja)
    with pytest.raises(RegraNegocioError, match="total"):
        vendas.registrar_sinal(id_, {"forma": "pix", "valor": "60000.01", "conta_financeira_id": loja["caixa"]},
                               USUARIO)


# ---------------------------------------------------------------- aprovação (RN-20, RN-21, RN-23)


def test_aprovacao_com_pagamento_misto_e_troca(conn, loja):
    venc = HOJE + timedelta(days=30)
    usado = {"modelo_id": loja["modelo"], "placa": "GHI7J89", "chassi": "9BWZZZ377VT004253",
             "ano_fabricacao": 2015, "ano_modelo": 2015, "preco_venda": "25000"}
    id_ = orcamento(loja, itens=[
        {"veiculo_id": loja["carros"][0], "preco_unitario": "60000"},
        {"acessorio_id": loja["tapete"], "quantidade": 2, "preco_unitario": "150"},
    ], pagamentos=[
        {"forma": "dinheiro", "valor": "5300", "conta_financeira_id": loja["caixa"]},
        {"forma": "cartao", "valor": "3000", "parcelas": 3, "primeiro_vencimento": venc},
        {"forma": "financiamento", "valor": "30000", "fornecedor_id": loja["financeira"], "percentual_retorno": "2",
         "primeiro_vencimento": venc},
        {"forma": "parcelado", "valor": "2000", "parcelas": 2, "primeiro_vencimento": venc},
        {"forma": "troca", "valor": "20000", "veiculo_novo": usado},
    ])
    antes = saldo_conta(conn, loja["caixa"])
    vendas.aprovar(id_, USUARIO)

    assert status_veiculo(conn, loja["carros"][0]) == "vendido"
    assert estoque.saldo_acessorio(loja["tapete"])["saldo"] == 3
    assert saldo_conta(conn, loja["caixa"]) == antes + Decimal("5300")

    detalhe = vendas.detalhe(id_)
    assert detalhe["venda"]["status"] == "aprovada" and detalhe["venda"]["data_venda"] == HOJE
    [troca] = [p for p in detalhe["pagamentos"] if p["forma"] == "troca"]
    assert status_veiculo(conn, troca["veiculo_id"]) == "em_preparacao"
    custo_troca = conn.execute("SELECT custo_aquisicao FROM vw_estoque_veiculos WHERE veiculo_id = %s",
                               (troca["veiculo_id"],)).fetchone()["custo_aquisicao"]
    assert custo_troca == Decimal("20000.00")

    titulos = sorted((t["origem"], t["devedor"], t["valor"]) for t in detalhe["contas_receber"])
    assert titulos == sorted([
        ("venda_cartao", "Operadora de cartão", Decimal("1000.00")),
        ("venda_cartao", "Operadora de cartão", Decimal("1000.00")),
        ("venda_cartao", "Operadora de cartão", Decimal("1000.00")),
        ("venda_financiamento", "Banco Fin", Decimal("30000.00")),
        ("retorno_financiamento", "Banco Fin", Decimal("600.00")),
        ("venda_parcelado", "Maria Cliente", Decimal("1000.00")),
        ("venda_parcelado", "Maria Cliente", Decimal("1000.00")),
    ])
    # custo do carro vendido continua visível para a margem
    [item] = [i for i in detalhe["itens"] if i["veiculo_id"]]
    assert item["custo_veiculo"] == Decimal("50000.00") and item["margem"] == Decimal("10000.00")


def test_troca_maior_que_o_total_gera_devolucao(conn, loja):
    usado = {"modelo_id": loja["modelo"], "placa": "GHI7J89", "chassi": "9BWZZZ377VT004253",
             "ano_fabricacao": 2018, "ano_modelo": 2018, "preco_venda": "70000"}
    id_ = orcamento(loja, pagamentos=[{"forma": "troca", "valor": "65000", "veiculo_novo": usado}])
    vendas.aprovar(id_, USUARIO)
    [devolucao] = vendas.detalhe(id_)["contas_pagar"]
    assert (devolucao["valor"], devolucao["origem"]) == (Decimal("5000.00"), "devolucao_venda")


def test_excedente_sem_troca_e_recusado(loja):
    id_ = orcamento(loja, pagamentos=[{"forma": "pix", "valor": "61000", "conta_financeira_id": loja["caixa"]}])
    with pytest.raises(RegraNegocioError, match="excedente"):
        vendas.aprovar(id_, USUARIO)


def test_soma_que_nao_fecha(loja):
    id_ = orcamento(loja, pagamentos=[{"forma": "pix", "valor": "59000", "conta_financeira_id": loja["caixa"]}])
    with pytest.raises(RegraNegocioError, match="Faltam R\\$ 1000"):
        vendas.aprovar(id_, USUARIO)


def test_venda_abaixo_do_custo_so_admin(conn, loja):
    id_ = orcamento(loja, itens=[{"veiculo_id": loja["carros"][0], "preco_unitario": "45000"}],
                    pagamentos=[{"forma": "pix", "valor": "45000", "conta_financeira_id": loja["caixa"]}])
    with pytest.raises(RegraNegocioError, match="abaixo do custo"):
        vendas.aprovar(id_, VENDEDOR_PERFIL)
    vendas.aprovar(id_, USUARIO)  # admin
    assert status_veiculo(conn, loja["carros"][0]) == "vendido"


def test_aprovacao_atomica_sem_saldo_de_acessorio(conn, loja):
    id_ = orcamento(loja, itens=[
        {"veiculo_id": loja["carros"][0], "preco_unitario": "60000"},
        {"acessorio_id": loja["tapete"], "quantidade": 6, "preco_unitario": "150"},
    ], pagamentos=[{"forma": "pix", "valor": "60900", "conta_financeira_id": loja["caixa"]}])
    caixa_antes = saldo_conta(conn, loja["caixa"])
    with pytest.raises(RegraNegocioError, match="Saldo insuficiente"):
        vendas.aprovar(id_, USUARIO)
    assert status_veiculo(conn, loja["carros"][0]) == "reservado"
    assert saldo_conta(conn, loja["caixa"]) == caixa_antes
    assert contar(conn, "movimentacoes_estoque", "origem = 'venda'") == 0
    assert vendas.detalhe(id_)["venda"]["status"] == "orcamento"


# ---------------------------------------------------------------- cancelamento (RN-24)


def _venda_com_troca(loja, valor_troca="20000"):
    usado = {"modelo_id": loja["modelo"], "placa": "GHI7J89", "chassi": "9BWZZZ377VT004253",
             "ano_fabricacao": 2015, "ano_modelo": 2015, "preco_venda": "25000"}
    venc = HOJE + timedelta(days=30)
    id_ = orcamento(loja, itens=[
        {"veiculo_id": loja["carros"][0], "preco_unitario": "60000"},
        {"acessorio_id": loja["tapete"], "quantidade": 1, "preco_unitario": "150"},
    ], pagamentos=[
        {"forma": "pix", "valor": "10150", "conta_financeira_id": loja["caixa"]},
        {"forma": "parcelado", "valor": "30000", "parcelas": 3, "primeiro_vencimento": venc},
        {"forma": "troca", "valor": valor_troca, "veiculo_novo": usado},
    ])
    vendas.aprovar(id_, USUARIO)
    return id_


def test_cancelar_gera_estornos_e_devolucao(conn, loja):
    id_ = _venda_com_troca(loja)
    troca = [p for p in vendas.detalhe(id_)["pagamentos"] if p["forma"] == "troca"][0]["veiculo_id"]
    vendas.cancelar(id_, "Cliente desistiu", USUARIO)

    assert status_veiculo(conn, loja["carros"][0]) == "disponivel"
    assert status_veiculo(conn, troca) == "cadastrado"
    assert estoque.saldo_acessorio(loja["tapete"])["saldo"] == 5
    estoque_troca = conn.execute("SELECT saldo, custo_aquisicao FROM vw_estoque_veiculos WHERE veiculo_id = %s",
                                 (troca,)).fetchone()
    assert (estoque_troca["saldo"], estoque_troca["custo_aquisicao"]) == (0, 0)

    detalhe = vendas.detalhe(id_)
    assert {t["status"] for t in detalhe["contas_receber"]} == {"estornada"}
    [devolucao] = detalhe["contas_pagar"]
    assert (devolucao["valor"], devolucao["status"]) == (Decimal("10150.00"), "aberta")  # o PIX já recebido
    assert [h["status_novo"] for h in detalhe["historico"]] == ["orcamento", "aprovada", "cancelada"]
    # o carro volta a poder ser vendido
    orcamento(loja)


def test_cancelar_bloqueado_se_a_troca_ja_foi_vendida(conn, loja):
    id_ = _venda_com_troca(loja)
    troca = [p for p in vendas.detalhe(id_)["pagamentos"] if p["forma"] == "troca"][0]["veiculo_id"]
    preparacao.liberar_para_venda(troca, USUARIO)
    outra = orcamento(loja, itens=[{"veiculo_id": troca, "preco_unitario": "25000"}],
                      pagamentos=[{"forma": "pix", "valor": "25000", "conta_financeira_id": loja["caixa"]}])
    vendas.aprovar(outra, USUARIO)
    with pytest.raises(RegraNegocioError, match="já foi vendido"):
        vendas.cancelar(id_, "Desistência", USUARIO)


def test_cancelar_bloqueado_se_a_troca_tem_preparacao(loja):
    id_ = _venda_com_troca(loja)
    troca = [p for p in vendas.detalhe(id_)["pagamentos"] if p["forma"] == "troca"][0]["veiculo_id"]
    preparacao.salvar_servico(None, {"veiculo_id": troca, "categoria": "estetica", "descricao": "Polimento",
                                     "valor": "300"}, USUARIO)
    with pytest.raises(RegraNegocioError, match="preparação"):
        vendas.cancelar(id_, "Desistência", USUARIO)


def test_cancelar_exige_aprovada_e_motivo(loja):
    id_ = orcamento(loja)
    with pytest.raises(RegraNegocioError, match="aprovadas"):
        vendas.cancelar(id_, "x", USUARIO)
    vendas.aprovar(id_, USUARIO)
    with pytest.raises(RegraNegocioError, match="Motivo"):
        vendas.cancelar(id_, " ", USUARIO)


def test_recibo_so_de_venda_aprovada(loja):
    from services import recibo

    id_ = orcamento(loja)
    with pytest.raises(RegraNegocioError, match="aprovada"):
        vendas.recibo(id_)
    vendas.aprovar(id_, USUARIO)
    html = recibo.gerar_html(vendas.recibo(id_))
    assert "Maria Cliente" in html and "ABC1D23" in html and "R$ 60.000,00" in html


# ---------------------------------------------------------------- venda direta (fechar)


def dados_venda(loja, itens=None, pagamentos=None, data=HOJE):
    return {"cliente_id": loja["cliente"], "vendedor_id": loja["vendedor_id"], "data_operacao": data,
            "itens": itens if itens is not None else [{"veiculo_id": loja["carros"][0], "preco_unitario": "60000"}],
            "pagamentos": pagamentos if pagamentos is not None else
            [{"forma": "pix", "valor": "60000", "conta_financeira_id": loja["caixa"]}]}


def test_fechar_venda_direta(conn, loja):
    antes = saldo_conta(conn, loja["caixa"])
    id_ = vendas.fechar(dados_venda(loja), USUARIO)
    venda = vendas.detalhe(id_)
    assert venda["venda"]["status"] == "aprovada" and venda["venda"]["data_venda"] == HOJE
    assert status_veiculo(conn, loja["carros"][0]) == "vendido"
    assert saldo_conta(conn, loja["caixa"]) - antes == Decimal("60000.00")
    assert [h["status_novo"] for h in venda["historico"]] == ["orcamento", "aprovada"]


def test_fechar_retroativo_com_troca_e_financiamento(conn, loja):
    dia = HOJE - timedelta(days=20)  # retroativa: não pode liberar a reserva no meio da operação
    usado = {"modelo_id": loja["modelo"], "placa": "GHI7J89", "chassi": "9BWZZZ377VT004253",
             "ano_fabricacao": 2015, "ano_modelo": 2015, "preco_venda": "25000"}
    id_ = vendas.fechar(dados_venda(loja, data=dia, pagamentos=[
        {"forma": "troca", "valor": "20000", "veiculo_novo": usado},
        {"forma": "financiamento", "valor": "40000", "fornecedor_id": loja["financeira"], "percentual_retorno": "1",
         "primeiro_vencimento": HOJE}]), USUARIO)
    detalhe = vendas.detalhe(id_)
    assert detalhe["venda"]["data_venda"] == dia
    assert {t["origem"] for t in detalhe["contas_receber"]} == {"venda_financiamento", "retorno_financiamento"}
    troca = conn.execute("SELECT status FROM veiculos WHERE placa = 'GHI7J89'").fetchone()
    assert troca["status"] == "em_preparacao"


def test_fechar_que_nao_fecha_nao_grava_nada(conn, loja):
    antes = contar(conn, "vendas")
    with pytest.raises(RegraNegocioError, match="Faltam"):
        vendas.fechar(dados_venda(loja, pagamentos=[{"forma": "pix", "valor": "100", "conta_financeira_id": loja["caixa"]}]),
                      USUARIO)
    assert contar(conn, "vendas") == antes
    assert status_veiculo(conn, loja["carros"][0]) == "disponivel"  # a reserva também voltou
