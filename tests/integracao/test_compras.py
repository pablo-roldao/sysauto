"""Compras integradas a Estoque e Financeiro (RN-04 a 08, RN-15, RN-16, RN-25/26)."""

from datetime import date, timedelta
from decimal import Decimal

import psycopg
import pytest

from services import acessorios, compras, estoque, financeiro, marcas_modelos, pessoas, veiculos
from services.erros import RegraNegocioError
from tests.integracao.conftest import USUARIO

HOJE = date.today()
ONTEM = HOJE - timedelta(days=1)


@pytest.fixture
def base():
    marca = marcas_modelos.criar_marca("Fiat", USUARIO)
    modelo = marcas_modelos.criar_modelo(marca, "Argo", USUARIO)
    vendedor = pessoas.criar("fornecedores", {"tipo": "vendedor_particular", "tipo_pessoa": "PF",
                                              "nome": "João Vendedor", "documento": "529.982.247-25"}, USUARIO)
    loja = pessoas.criar("fornecedores", {"tipo": "acessorios", "tipo_pessoa": "PJ",
                                          "nome": "Auto Peças Ltda", "documento": "11.222.333/0001-81"}, USUARIO)
    caixa = financeiro.criar_conta({"nome": "Caixa", "tipo": "caixa"}, USUARIO)
    banco = financeiro.criar_conta({"nome": "Banco X", "tipo": "banco"}, USUARIO)
    return {"modelo": modelo, "vendedor": vendedor, "loja": loja, "caixa": caixa, "banco": banco}


def ficha(base, placa="ABC1D23", chassi="9BWZZZ377VT004251"):
    return {"modelo_id": base["modelo"], "placa": placa, "chassi": chassi, "ano_fabricacao": 2020,
            "ano_modelo": 2021, "preco_venda": "60000"}


def compra_veiculo(base, *, valor="50000", pagamentos=None, debitos=None, veiculo_id=None, data=ONTEM, **ficha_kw):
    dados = {"tipo": "veiculo", "fornecedor_id": base["vendedor"], "valor_veiculo": valor, "data_operacao": data,
             "pagamentos": pagamentos if pagamentos is not None else
             [{"forma": "pix", "valor": valor, "conta_financeira_id": base["caixa"]}],
             "debitos": debitos or []}
    if veiculo_id:
        dados["veiculo_id"] = veiculo_id
    else:
        dados["veiculo_novo"] = ficha(base, **ficha_kw)
    return compras.salvar_rascunho(None, dados, USUARIO)


def saldo_conta(conn, conta_id):
    return conn.execute("SELECT saldo FROM vw_saldo_contas_financeiras WHERE id = %s", (conta_id,)).fetchone()["saldo"]


def veiculo_da_compra(conn, compra_id):
    return conn.execute("SELECT v.* FROM compras c JOIN veiculos v ON v.id = c.veiculo_id WHERE c.id = %s",
                        (compra_id,)).fetchone()


# ---------------------------------------------------------------- compra de veículo


def test_rascunho_cria_ficha_e_nao_gera_efeitos(conn, base):
    id_ = compra_veiculo(base)
    veiculo = veiculo_da_compra(conn, id_)
    assert veiculo["status"] == "cadastrado"
    assert conn.execute("SELECT count(*) AS n FROM movimentacoes_estoque").fetchone()["n"] == 0
    assert conn.execute("SELECT count(*) AS n FROM movimentacoes_financeiras").fetchone()["n"] == 0
    assert [h["status_novo"] for h in compras.detalhe(id_)["historico"]] == ["rascunho"]


def test_aprovar_a_vista_com_debitos(conn, base):
    debitos = [
        {"tipo": "ipva", "credor": "DETRAN-PE", "valor": "1200", "descontado": True},
        {"tipo": "multa", "credor": "DETRAN-PE", "valor": "300", "descontado": False},
    ]
    id_ = compra_veiculo(base, debitos=debitos,
                         pagamentos=[{"forma": "pix", "valor": "48800", "conta_financeira_id": base["caixa"]}])
    compras.aprovar(id_, USUARIO)

    veiculo = veiculo_da_compra(conn, id_)
    assert veiculo["status"] == "em_preparacao"
    historico = veiculos.historico(veiculo["id"])
    assert [h["status_novo"] for h in historico] == ["cadastrado", "em_preparacao"]
    assert historico[-1]["data_operacao"] == ONTEM

    estoque_v = conn.execute("SELECT * FROM vw_estoque_veiculos WHERE veiculo_id = %s", (veiculo["id"],)).fetchone()
    assert estoque_v["saldo"] == 1 and estoque_v["custo_acumulado"] == Decimal("50000.00")
    assert estoque_v["data_entrada"] == ONTEM

    assert saldo_conta(conn, base["caixa"]) == Decimal("-48800.00")
    titulos = compras.detalhe(id_)["contas_pagar"]
    assert [(t["favorecido"], t["valor"], t["origem"], t["vencimento"]) for t in titulos] == [
        ("DETRAN-PE", Decimal("1200.00"), "debito_veiculo", ONTEM)]  # multa informativa não gera título

    detalhe = compras.detalhe(id_)
    assert detalhe["compra"]["status"] == "aprovada"
    assert [h["status_novo"] for h in detalhe["historico"]] == ["rascunho", "aprovada"]
    assert all(m["usuario_email"] == USUARIO for m in detalhe["movimentacoes_estoque"])


def test_aprovar_parcelado_divide_centavos_e_vencimentos(conn, base):
    id_ = compra_veiculo(base, valor="10000", pagamentos=[
        {"forma": "parcelado", "valor": "10000", "parcelas": 3, "primeiro_vencimento": date(2027, 1, 31)}])
    compras.aprovar(id_, USUARIO)
    titulos = compras.detalhe(id_)["contas_pagar"]
    assert [t["valor"] for t in titulos] == [Decimal("3333.33"), Decimal("3333.33"), Decimal("3333.34")]
    assert [t["vencimento"] for t in titulos] == [date(2027, 1, 31), date(2027, 2, 28), date(2027, 3, 31)]
    assert {t["favorecido"] for t in titulos} == {"João Vendedor"}
    assert {t["status"] for t in titulos} == {"aberta"}
    assert conn.execute("SELECT count(*) AS n FROM movimentacoes_financeiras").fetchone()["n"] == 0


def test_pagamento_misto(conn, base):
    id_ = compra_veiculo(base, valor="30000", pagamentos=[
        {"forma": "dinheiro", "valor": "5000", "conta_financeira_id": base["caixa"]},
        {"forma": "transferencia", "valor": "15000", "conta_financeira_id": base["banco"]},
        {"forma": "parcelado", "valor": "10000", "parcelas": 2, "primeiro_vencimento": HOJE},
    ])
    compras.aprovar(id_, USUARIO)
    assert saldo_conta(conn, base["caixa"]) == Decimal("-5000.00")
    assert saldo_conta(conn, base["banco"]) == Decimal("-15000.00")
    assert len(compras.detalhe(id_)["contas_pagar"]) == 2


def test_soma_dos_pagamentos_precisa_fechar(base):
    id_ = compra_veiculo(base, pagamentos=[{"forma": "pix", "valor": "40000", "conta_financeira_id": base["caixa"]}])
    with pytest.raises(RegraNegocioError, match="precisa fechar"):
        compras.aprovar(id_, USUARIO)


def test_debitos_maiores_que_o_valor(base):
    id_ = compra_veiculo(base, valor="1000", pagamentos=[],
                         debitos=[{"tipo": "gravame", "credor": "Banco Y", "valor": "1500", "descontado": True}])
    with pytest.raises(RegraNegocioError, match="maiores que o valor"):
        compras.aprovar(id_, USUARIO)


@pytest.mark.parametrize("ajuste, erro", [
    ({"fornecedor_id": "LOJA"}, "vendedor particular"),
    ({"data_operacao": HOJE + timedelta(days=1)}, "futuro"),
    ({"valor_veiculo": "0"}, "maior que zero"),
    ({"pagamentos": [{"forma": "pix", "valor": "10"}]}, "conta financeira"),
    ({"pagamentos": [{"forma": "parcelado", "valor": "10", "parcelas": 2}]}, "primeiro vencimento"),
])
def test_validacoes_do_rascunho(base, ajuste, erro):
    dados = {"tipo": "veiculo", "fornecedor_id": base["vendedor"], "valor_veiculo": "100", "data_operacao": ONTEM,
             "veiculo_novo": ficha(base), "pagamentos": [], "debitos": []}
    dados.update(ajuste)
    if dados["fornecedor_id"] == "LOJA":  # fornecedor de acessórios numa compra de veículo
        dados["fornecedor_id"] = base["loja"]
    with pytest.raises(RegraNegocioError, match=erro):
        compras.salvar_rascunho(None, dados, USUARIO)


def test_aprovar_duas_vezes(base):
    id_ = compra_veiculo(base)
    compras.aprovar(id_, USUARIO)
    with pytest.raises(RegraNegocioError, match="rascunho podem ser aprovadas"):
        compras.aprovar(id_, USUARIO)


def test_ficha_existente_e_unicidade_da_compra_viva(conn, base):
    veiculo_id = veiculos.criar(ficha(base), USUARIO)
    primeira = compra_veiculo(base, veiculo_id=veiculo_id)
    with pytest.raises(RegraNegocioError, match="outra compra"):
        compra_veiculo(base, veiculo_id=veiculo_id)
    compras.recusar(primeira, "desistiu", USUARIO)
    segunda = compra_veiculo(base, veiculo_id=veiculo_id)  # recusada libera o veículo
    compras.aprovar(segunda, USUARIO)
    # ficha que já está no estoque não entra em nova compra
    with pytest.raises(RegraNegocioError, match="Cadastrado"):
        compra_veiculo(base, veiculo_id=veiculo_id)


def test_recusar_nao_gera_efeitos(conn, base):
    id_ = compra_veiculo(base)
    compras.recusar(id_, "preço alto", USUARIO)
    assert compras.detalhe(id_)["compra"]["status"] == "recusada"
    assert veiculo_da_compra(conn, id_)["status"] == "cadastrado"
    assert conn.execute("SELECT count(*) AS n FROM movimentacoes_estoque").fetchone()["n"] == 0
    with pytest.raises(RegraNegocioError, match="rascunho podem ser aprovadas"):
        compras.aprovar(id_, USUARIO)


def test_editar_rascunho_substitui_linhas(base):
    id_ = compra_veiculo(base)
    dados = {"tipo": "veiculo", "fornecedor_id": base["vendedor"], "valor_veiculo": "45000", "data_operacao": ONTEM,
             "veiculo_id": compras.detalhe(id_)["compra"]["veiculo_id"],
             "pagamentos": [{"forma": "dinheiro", "valor": "45000", "conta_financeira_id": base["banco"]}]}
    compras.salvar_rascunho(id_, dados, USUARIO)
    detalhe = compras.detalhe(id_)
    assert detalhe["compra"]["valor_bruto"] == Decimal("45000.00")
    assert [(p["forma"], p["valor"]) for p in detalhe["pagamentos"]] == [("dinheiro", Decimal("45000.00"))]
    compras.aprovar(id_, USUARIO)
    with pytest.raises(RegraNegocioError, match="rascunho podem ser editadas"):
        compras.salvar_rascunho(id_, dados, USUARIO)


def test_aprovacao_e_atomica(conn, base):
    id_ = compra_veiculo(base, valor="1000", pagamentos=[
        {"forma": "parcelado", "valor": "500", "parcelas": 1, "primeiro_vencimento": HOJE},
        {"forma": "pix", "valor": "500", "conta_financeira_id": base["caixa"]}])
    # a conta é referenciada pelo pagamento do rascunho: "excluir" a inativa (RN-03)
    assert financeiro.excluir_conta(base["caixa"], USUARIO) == "inativado"
    with pytest.raises(RegraNegocioError, match="inativa"):
        compras.aprovar(id_, USUARIO)
    assert veiculo_da_compra(conn, id_)["status"] == "cadastrado"
    for tabela in ("movimentacoes_estoque", "movimentacoes_financeiras", "contas_pagar"):
        assert conn.execute(f"SELECT count(*) AS n FROM {tabela}").fetchone()["n"] == 0
    assert compras.detalhe(id_)["compra"]["status"] == "rascunho"


# ---------------------------------------------------------------- cancelamento


def test_cancelar_estorna_tudo(conn, base):
    id_ = compra_veiculo(base, valor="20000", pagamentos=[
        {"forma": "pix", "valor": "8000", "conta_financeira_id": base["caixa"]},
        {"forma": "parcelado", "valor": "11000", "parcelas": 2, "primeiro_vencimento": HOJE}],
        debitos=[{"tipo": "ipva", "credor": "DETRAN-PE", "valor": "1000", "descontado": True}])
    compras.aprovar(id_, USUARIO)
    compras.cancelar(id_, "documentação irregular", USUARIO)

    veiculo = veiculo_da_compra(conn, id_)
    assert veiculo["status"] == "cadastrado"
    assert [h["status_novo"] for h in veiculos.historico(veiculo["id"])] == ["cadastrado", "em_preparacao", "cadastrado"]
    estoque_v = conn.execute("SELECT * FROM vw_estoque_veiculos WHERE veiculo_id = %s", (veiculo["id"],)).fetchone()
    assert estoque_v["saldo"] == 0 and estoque_v["custo_acumulado"] == 0

    assert saldo_conta(conn, base["caixa"]) == 0
    detalhe = compras.detalhe(id_)
    assert len(detalhe["movimentacoes_financeiras"]) == 2  # original + estorno, nada apagado
    assert len(detalhe["movimentacoes_estoque"]) == 2
    assert {t["status"] for t in detalhe["contas_pagar"]} == {"estornada"}
    assert len(detalhe["contas_pagar"]) == 3
    assert detalhe["compra"]["status"] == "cancelada"
    assert detalhe["historico"][-1]["motivo"] == "documentação irregular"

    # o veículo cancelado pode entrar numa nova compra
    nova = compra_veiculo(base, veiculo_id=veiculo["id"])
    compras.aprovar(nova, USUARIO)


def test_cancelar_bloqueado_se_veiculo_saiu_da_preparacao(conn, base):
    id_ = compra_veiculo(base)
    compras.aprovar(id_, USUARIO)
    conn.execute("UPDATE veiculos SET status = 'disponivel'")  # simula a liberação da Preparação
    with pytest.raises(RegraNegocioError, match="saiu da preparação"):
        compras.cancelar(id_, "erro", USUARIO)


def test_cancelar_exige_aprovada_e_motivo(base):
    id_ = compra_veiculo(base)
    with pytest.raises(RegraNegocioError, match="aprovadas podem ser canceladas"):
        compras.cancelar(id_, "x", USUARIO)
    compras.aprovar(id_, USUARIO)
    with pytest.raises(RegraNegocioError, match="Motivo"):
        compras.cancelar(id_, " ", USUARIO)


def test_veiculo_com_movimentacao_e_inativado_nao_excluido(base):
    id_ = compra_veiculo(base)
    compras.aprovar(id_, USUARIO)
    compras.cancelar(id_, "erro", USUARIO)  # volta a 'cadastrado', mas tem movimentação
    veiculo_id = compras.detalhe(id_)["compra"]["veiculo_id"]
    assert veiculos.excluir(veiculo_id, USUARIO) == "inativado"


# ---------------------------------------------------------------- acessórios


@pytest.fixture
def tapete():
    return acessorios.criar({"codigo": "TAP-01", "nome": "Tapete", "preco_venda": "150", "estoque_minimo": 5},
                            USUARIO)


def compra_acessorios(base, itens, pagamentos):
    return compras.salvar_rascunho(None, {"tipo": "acessorios", "fornecedor_id": base["loja"],
                                          "data_operacao": ONTEM, "itens": itens, "pagamentos": pagamentos}, USUARIO)


def test_compra_de_acessorios_e_custo_medio(conn, base, tapete):
    primeira = compra_acessorios(base, [{"acessorio_id": tapete, "quantidade": 10, "custo_unitario": "10"}],
                                 [{"forma": "pix", "valor": "100", "conta_financeira_id": base["caixa"]}])
    compras.aprovar(primeira, USUARIO)
    assert estoque.saldo_acessorio(tapete)["custo_medio"] == Decimal("10.00")
    segunda = compra_acessorios(base, [{"acessorio_id": tapete, "quantidade": 10, "custo_unitario": "20"}],
                                [{"forma": "parcelado", "valor": "200", "parcelas": 1, "primeiro_vencimento": HOJE}])
    compras.aprovar(segunda, USUARIO)

    saldo = estoque.saldo_acessorio(tapete)
    assert saldo["saldo"] == 20 and saldo["valor_estoque"] == Decimal("300.00")
    assert saldo["custo_medio"] == Decimal("15.00") and not saldo["abaixo_minimo"]
    titulos = compras.detalhe(segunda)["contas_pagar"]
    assert [(t["favorecido"], t["valor"], t["origem"]) for t in titulos] == [
        ("Auto Peças Ltda", Decimal("200.00"), "compra_acessorio")]


def test_acessorios_validacoes(base, tapete):
    with pytest.raises(RegraNegocioError, match="pelo menos um item"):
        compra_acessorios(base, [], [])
    with pytest.raises(RegraNegocioError, match="fornecedor de acessórios"):
        compras.salvar_rascunho(None, {"tipo": "acessorios", "fornecedor_id": base["vendedor"],
                                       "itens": [{"acessorio_id": tapete, "quantidade": 1, "custo_unitario": "1"}]},
                                USUARIO)
    with pytest.raises(RegraNegocioError, match="mais de uma vez"):
        compra_acessorios(base, [{"acessorio_id": tapete, "quantidade": 1, "custo_unitario": "1"},
                                 {"acessorio_id": tapete, "quantidade": 2, "custo_unitario": "1"}], [])


def test_saldo_negativo_bloqueado(conn, base, tapete):
    with pytest.raises(RegraNegocioError, match="Saldo insuficiente"):
        estoque.ajustar_acessorio(tapete, -1, "avaria", USUARIO)
    id_ = compra_acessorios(base, [{"acessorio_id": tapete, "quantidade": 3, "custo_unitario": "10"}],
                            [{"forma": "pix", "valor": "30", "conta_financeira_id": base["caixa"]}])
    compras.aprovar(id_, USUARIO)
    estoque.ajustar_acessorio(tapete, -2, "avaria", USUARIO)  # consome 2 das 3
    assert estoque.saldo_acessorio(tapete)["saldo"] == 1
    assert estoque.saldo_acessorio(tapete)["abaixo_minimo"]
    with pytest.raises(RegraNegocioError, match="Saldo insuficiente"):
        compras.cancelar(id_, "devolução", USUARIO)  # estornar 3 com saldo 1
    assert compras.detalhe(id_)["compra"]["status"] == "aprovada"  # nada mudou
    assert saldo_conta(conn, base["caixa"]) == Decimal("-30.00")


def test_ajuste_de_entrada_usa_custo_medio(base, tapete):
    with pytest.raises(RegraNegocioError, match="informe o custo"):
        estoque.ajustar_acessorio(tapete, 2, "sobra", USUARIO)
    estoque.ajustar_acessorio(tapete, 4, "inventário inicial", USUARIO, custo_unitario="12,50")
    estoque.ajustar_acessorio(tapete, 1, "sobra", USUARIO)
    saldo = estoque.saldo_acessorio(tapete)
    assert saldo["saldo"] == 5 and saldo["custo_medio"] == Decimal("12.50")


# ---------------------------------------------------------------- imutabilidade


def test_livros_razao_sao_imutaveis(conn, base):
    id_ = compra_veiculo(base)
    compras.aprovar(id_, USUARIO)
    for comando in ("UPDATE movimentacoes_estoque SET custo_unitario = 1",
                    "DELETE FROM movimentacoes_estoque",
                    "UPDATE movimentacoes_financeiras SET valor = 1",
                    "DELETE FROM movimentacoes_financeiras",
                    "UPDATE compra_status_historico SET motivo = 'x'",
                    "UPDATE veiculo_status_historico SET motivo = 'x'"):
        with pytest.raises(psycopg.errors.RestrictViolation, match="imutável"):
            conn.execute(comando)
