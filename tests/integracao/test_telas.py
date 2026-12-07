"""Smoke test das telas com streamlit.testing (sem navegador). O login Google é
substituído pondo o usuário autorizado direto na sessão."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from core.auth import CHAVE_SESSAO, Usuario
from services import marcas_modelos, pessoas, veiculos
from tests.integracao.conftest import USUARIO

RAIZ = Path(__file__).resolve().parents[2]

PAGINAS = [
    "pages/inicio.py",
    "pages/cadastros/clientes.py",
    "pages/cadastros/fornecedores.py",
    "pages/cadastros/vendedores.py",
    "pages/cadastros/marcas_modelos.py",
    "pages/estoque/veiculos.py",
    "pages/estoque/acessorios.py",
    "pages/admin/usuarios.py",
    "pages/compras/compras.py",
    "pages/financeiro/contas_financeiras.py",
    "pages/financeiro/contas_pagar.py",
    "pages/financeiro/contas_receber.py",
    "pages/financeiro/despesas.py",
    "pages/financeiro/fluxo_caixa.py",
    "pages/preparacao/preparacao.py",
    "pages/vendas/vendas.py",
]


def abrir(pagina: str, perfil: str = "admin") -> AppTest:
    at = AppTest.from_file(str(RAIZ / pagina), default_timeout=30)
    at.session_state[CHAVE_SESSAO] = Usuario(email=USUARIO, nome="Teste Silva", perfil=perfil)
    return at.run()


@pytest.mark.parametrize("pagina", PAGINAS)
def test_tela_abre_sem_erro(pagina):
    at = abrir(pagina)
    assert not at.exception, at.exception


def test_tela_lista_registros_existentes():
    pessoas.criar("clientes", {"tipo_pessoa": "PF", "nome": "Maria Lista", "documento": "529.982.247-25"}, USUARIO)
    marca = marcas_modelos.criar_marca("Fiat", USUARIO)
    modelo = marcas_modelos.criar_modelo(marca, "Argo", USUARIO)
    veiculos.criar({"modelo_id": modelo, "placa": "ABC1D23", "chassi": "9BWZZZ377VT004251",
                    "ano_fabricacao": 2021, "ano_modelo": 2021, "preco_venda": "50000"}, USUARIO)

    at = abrir("pages/cadastros/clientes.py")
    tabela = at.dataframe[0].value
    assert list(tabela["Nome"]) == ["Maria Lista"]
    assert list(tabela["CPF/CNPJ"]) == ["529.982.247-25"]

    at = abrir("pages/estoque/veiculos.py")
    tabela = at.dataframe[0].value
    assert list(tabela["Placa"]) == ["ABC1D23"]
    assert list(tabela["Status"]) == ["Cadastrado"]
    assert list(tabela["Preço anunciado"]) == ["R$ 50.000,00"]


def test_busca_filtra():
    for nome, doc in (("Ana", "529.982.247-25"), ("Bruno", "111.444.777-35")):
        pessoas.criar("clientes", {"tipo_pessoa": "PF", "nome": nome, "documento": doc}, USUARIO)
    at = abrir("pages/cadastros/clientes.py")
    at.text_input(key="clientes_busca").input("bru").run()
    assert list(at.dataframe[0].value["Nome"]) == ["Bruno"]


def test_botao_novo_abre_formulario():
    at = abrir("pages/cadastros/clientes.py")
    at.button(key="clientes_novo").click().run()
    assert not at.exception
    assert at.text_input(key="cli_nome") is not None


def test_app_sem_secrets_mostra_configuracao_pendente(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    # ignora o secrets.toml local (st.secrets e arquivo): simula um ambiente sem configuração
    monkeypatch.setattr("core.config._secrets", lambda: {})
    at = AppTest.from_file(str(RAIZ / "app.py"), default_timeout=30).run()
    assert not at.exception
    assert any("Configuração pendente" in w.value for w in at.warning)


def test_criar_cliente_pela_tela(conn):
    at = abrir("pages/cadastros/clientes.py")
    at.button(key="clientes_novo").click().run()
    at.text_input(key="cli_nome").input("Cliente Via Tela")
    at.text_input(key="cli_doc").input("529.982.247-25")
    at.button(key="clientes_salvar").click().run()
    assert not at.exception
    linha = conn.execute("SELECT nome, usuario_email FROM clientes").fetchone()
    assert linha == {"nome": "Cliente Via Tela", "usuario_email": USUARIO}


def test_erro_de_validacao_aparece_na_tela(conn):
    at = abrir("pages/cadastros/clientes.py")
    at.button(key="clientes_novo").click().run()
    at.text_input(key="cli_nome").input("Fulano")
    at.text_input(key="cli_doc").input("123.456.789-00")
    at.button(key="clientes_salvar").click().run()
    assert any("CPF inválido" in e.value for e in at.error)
    assert conn.execute("SELECT count(*) AS n FROM clientes").fetchone()["n"] == 0


@pytest.mark.parametrize("pagina", ["pages/estoque/veiculos.py", "pages/estoque/acessorios.py"])
def test_estoque_so_consulta_para_vendedor(pagina):
    botoes_admin = {b.label for b in abrir(pagina).button}
    assert {"Novo", "Editar", "Excluir", "Reativar"} <= botoes_admin
    at = abrir(pagina, perfil="vendedor")
    assert not at.exception
    assert not {"Novo", "Editar", "Excluir", "Reativar"} & {b.label for b in at.button}
    assert any("só de consulta" in c.value for c in at.caption)


def test_tela_usuarios_inativa_em_vez_de_excluir():
    from services import usuarios

    usuarios.autorizar(USUARIO, "Teste", admins={USUARIO})
    at = abrir("pages/admin/usuarios.py")
    assert list(at.dataframe[0].value["E-mail"]) == [USUARIO]
    rotulos = {b.label for b in at.button}
    assert "Inativar" in rotulos and "Excluir" not in rotulos


def _compra_aprovada():
    from services import compras, financeiro

    marca = marcas_modelos.criar_marca("Fiat", USUARIO)
    modelo = marcas_modelos.criar_modelo(marca, "Argo", USUARIO)
    vendedor = pessoas.criar("fornecedores", {"tipo": "vendedor_particular", "tipo_pessoa": "PF",
                                              "nome": "João Vendedor", "documento": "529.982.247-25"}, USUARIO)
    caixa = financeiro.criar_conta({"nome": "Caixa", "tipo": "caixa"}, USUARIO)
    id_ = compras.salvar_rascunho(None, {
        "tipo": "veiculo", "fornecedor_id": vendedor, "valor_veiculo": "40000",
        "veiculo_novo": {"modelo_id": modelo, "placa": "ABC1D23", "chassi": "9BWZZZ377VT004251",
                         "ano_fabricacao": 2020, "ano_modelo": 2020, "preco_venda": "50000"},
        "pagamentos": [{"forma": "pix", "valor": "39000", "conta_financeira_id": caixa}],
        "debitos": [{"tipo": "ipva", "credor": "DETRAN-PE", "valor": "1000", "descontado": True}],
    }, USUARIO)
    compras.aprovar(id_, USUARIO)
    return id_


def test_telas_refletem_a_compra_aprovada():
    _compra_aprovada()
    at = abrir("pages/compras/compras.py")
    tabela = at.dataframe[0].value
    assert list(tabela["Status"]) == ["Aprovada"]
    assert list(tabela["Líquido"]) == ["R$ 39.000,00"]

    tabela = abrir("pages/estoque/veiculos.py").dataframe[0].value
    assert list(tabela["Status"]) == ["Em preparação"]
    assert list(tabela["Custo acumulado"]) == ["R$ 40.000,00"]
    assert list(tabela["Dias em estoque"]) == [0]

    tabela = abrir("pages/financeiro/contas_financeiras.py").dataframe[0].value
    assert list(tabela["Saldo"]) == ["R$ -39.000,00"]

    at = abrir("pages/financeiro/contas_pagar.py")
    assert list(at.dataframe[0].value["Favorecido"]) == ["DETRAN-PE"]


@pytest.mark.parametrize("botao", ["cp_nova_veiculo", "cp_nova_acessorios"])
def test_nova_compra_abre_formulario(botao):
    at = abrir("pages/compras/compras.py")
    at.button(key=botao).click().run()
    assert not at.exception, at.exception
    assert at.button(key="cpf_salvar")


def test_acessorio_abaixo_do_minimo_tem_alerta():
    from services import acessorios

    acessorios.criar({"codigo": "TAP-01", "nome": "Tapete", "preco_venda": "150", "estoque_minimo": 2}, USUARIO)
    tabela = abrir("pages/estoque/acessorios.py").dataframe[0].value
    assert list(tabela["Saldo"]) == ["⚠ 0"]


def test_fluxo_de_compra_de_acessorios_pela_tela():
    """Nova compra → itens e pagamento no data_editor → salvar rascunho → aprovar → estoque e caixa."""
    from services import acessorios, compras, estoque, financeiro

    tapete = acessorios.criar({"codigo": "TAP-01", "nome": "Tapete", "preco_venda": "150"}, USUARIO)
    loja = pessoas.criar("fornecedores", {"tipo": "acessorios", "tipo_pessoa": "PJ", "nome": "Auto Peças",
                                          "documento": "11.222.333/0001-81"}, USUARIO)
    financeiro.criar_conta({"nome": "Caixa", "tipo": "caixa"}, USUARIO)

    at = abrir("pages/compras/compras.py")
    at.button(key="cp_nova_acessorios").click().run()
    at.selectbox(key="cpf_fornecedor").select(loja)
    at.session_state["cpf_itens"] = {"edited_rows": {}, "deleted_rows": [], "added_rows": [
        {"acessorio": "TAP-01 - Tapete", "quantidade": 10, "custo_unitario": 12.5}]}
    at.session_state["cpf_pagamentos"] = {"edited_rows": {}, "deleted_rows": [], "added_rows": [
        {"forma": "PIX", "valor": 125.0, "conta": "Caixa"}]}
    at.button(key="cpf_salvar").click().run()
    assert not at.exception, at.exception
    assert not at.error, [e.value for e in at.error]

    [compra] = compras.listar()
    assert compra["status"] == "rascunho" and compra["valor_bruto"] == 125

    compras.aprovar(compra["id"], USUARIO)  # a aprovação pela tela depende de selecionar a linha (só no navegador)
    assert estoque.saldo_acessorio(tapete)["saldo"] == 10
    tabela = abrir("pages/estoque/acessorios.py").dataframe[0].value
    assert list(tabela["Saldo"]) == ["10"] and list(tabela["Custo médio"]) == ["R$ 12,50"]


def _carro_disponivel():
    """Compra aprovada + liberação: um Fiat Argo ABC1D23 disponível, custo 40.000."""
    from services import compras, preparacao

    id_ = _compra_aprovada()
    veiculo = compras.detalhe(id_)["compra"]["veiculo_id"]
    preparacao.liberar_para_venda(veiculo, USUARIO)
    return veiculo


def test_tela_preparacao_lista_custos():
    _compra_aprovada()
    at = abrir("pages/preparacao/preparacao.py")
    tabela = at.dataframe[0].value
    assert list(tabela["Placa"]) == ["ABC1D23"]
    assert list(tabela["Custo total"]) == ["R$ 40.000,00"]
    assert list(tabela["Serviços abertos"]) == [0]


def test_orcamento_pelo_formulario_reserva_o_veiculo():
    from services import vendas

    veiculo = _carro_disponivel()
    cliente = pessoas.criar("clientes", {"tipo_pessoa": "PF", "nome": "Maria Cliente",
                                         "documento": "111.444.777-35"}, USUARIO)
    vendedor = pessoas.criar("vendedores", {"nome": "Carlos Vendas", "cpf": "390.533.447-05"}, USUARIO)

    at = abrir("pages/vendas/vendas.py")
    at.button(key="vd_novo").click().run()
    at.selectbox(key="vdf_cliente").select(cliente)
    at.selectbox(key="vdf_vendedor").select(vendedor)
    at.multiselect(key="vdf_veiculos").select(veiculo).run()
    assert at.number_input(key=f"vdf_preco_{veiculo}").value == 50000.0  # preço anunciado sugerido
    at.session_state["vdf_pagamentos"] = {"edited_rows": {}, "deleted_rows": [], "added_rows": [
        {"forma": "PIX", "valor": 50000.0, "conta": "Caixa"}]}
    at.button(key="vdf_salvar").click().run()
    assert not at.exception, at.exception
    assert not at.error, [e.value for e in at.error]

    [venda] = vendas.listar()
    assert venda["situacao"] == "orcamento" and venda["total"] == 50000
    assert veiculos.obter(veiculo)["status"] == "reservado"
    tabela = at.dataframe[0].value
    assert list(tabela["Situação"]) == ["Orçamento"]


def test_contas_a_receber_lista_titulos_da_venda():
    from datetime import date, timedelta

    from services import vendas

    veiculo = _carro_disponivel()
    cliente = pessoas.criar("clientes", {"tipo_pessoa": "PF", "nome": "Maria Cliente",
                                         "documento": "111.444.777-35"}, USUARIO)
    vendedor = pessoas.criar("vendedores", {"nome": "Carlos Vendas", "cpf": "390.533.447-05"}, USUARIO)
    id_ = vendas.salvar_orcamento(None, {
        "cliente_id": cliente, "vendedor_id": vendedor, "validade_dias": 7,
        "itens": [{"veiculo_id": veiculo, "preco_unitario": "50000"}],
        "pagamentos": [{"forma": "parcelado", "valor": "50000", "parcelas": 2,
                        "primeiro_vencimento": date.today() + timedelta(days=30)}]}, USUARIO)
    vendas.aprovar(id_, USUARIO)

    at = abrir("pages/financeiro/contas_receber.py")
    tabela = at.dataframe[0].value
    assert list(tabela["Devedor"]) == ["Maria Cliente", "Maria Cliente"]
    assert list(tabela["Valor"]) == ["R$ 25.000,00", "R$ 25.000,00"]


def selecionar_linha(at: AppTest, chave: str, linha: int = 0) -> AppTest:
    """Seleção de linha de st.dataframe (no navegador é um clique)."""
    at.session_state[chave] = {"selection": {"rows": [linha], "columns": [], "cells": []}}
    return at.run()


def test_servico_pela_tela_bloqueia_liberacao():
    from services import preparacao

    _compra_aprovada()
    at = selecionar_linha(abrir("pages/preparacao/preparacao.py"), "prep_tabela")
    assert not at.button(key="prep_liberar").disabled
    at.button(key="prep_novo_servico").click().run()
    at.text_input(key="srv_descricao").input("Alinhamento")
    at.number_input(key="srv_valor").set_value(120.0)
    at.button(key="srv_salvar").click().run()
    assert not at.exception, at.exception
    assert not at.error, [e.value for e in at.error]

    [veiculo] = preparacao.veiculos()
    assert veiculo["servicos_abertos"] == 1
    at = selecionar_linha(abrir("pages/preparacao/preparacao.py"), "prep_tabela")
    assert at.button(key="prep_liberar").disabled  # RN-13


def test_aprovar_venda_pela_tela_e_recibo():
    from services import financeiro, vendas

    veiculo = _carro_disponivel()
    cliente = pessoas.criar("clientes", {"tipo_pessoa": "PF", "nome": "Maria Cliente",
                                         "documento": "111.444.777-35"}, USUARIO)
    vendedor = pessoas.criar("vendedores", {"nome": "Carlos Vendas", "cpf": "390.533.447-05"}, USUARIO)
    caixa = financeiro.listar_contas()[0]["id"]
    id_ = vendas.salvar_orcamento(None, {
        "cliente_id": cliente, "vendedor_id": vendedor, "validade_dias": 7,
        "itens": [{"veiculo_id": veiculo, "preco_unitario": "50000"}],
        "pagamentos": [{"forma": "pix", "valor": "50000", "conta_financeira_id": caixa}]}, USUARIO)

    at = selecionar_linha(abrir("pages/vendas/vendas.py"), "vd_tabela")
    at.button(key="vd_aprovar").click().run()
    assert at.table or at.dataframe  # margem por veículo no diálogo
    at.button(key="vda_conf_aprovar").click().run()
    assert not at.exception, at.exception
    assert not at.error, [e.value for e in at.error]
    assert vendas.detalhe(id_)["venda"]["status"] == "aprovada"

    at = selecionar_linha(abrir("pages/vendas/vendas.py"), "vd_tabela")
    assert at.get("download_button"), "recibo disponível para venda aprovada"
    assert at.button(key="vd_cancelar").disabled is False


# ---------------------------------------------------------------- financeiro


def test_baixa_pela_tela_de_contas_a_pagar():
    from services import financeiro

    _compra_aprovada()  # gera a conta a pagar do IPVA (1.000 ao DETRAN-PE)
    [caixa] = financeiro.listar_contas()
    at = selecionar_linha(abrir("pages/financeiro/contas_pagar.py"), "cp_tabela")
    at.button(key="cp_baixar").click().run()
    assert at.number_input(key="cpb_valor").value == 1000.0  # começa no saldo
    at.selectbox(key="cpb_conta").set_value(caixa["id"])
    at.button(key="cpb_salvar").click().run()
    assert not at.exception, at.exception
    assert not at.error, [e.value for e in at.error]

    [titulo] = financeiro.listar_contas_pagar()
    assert titulo["status"] == "quitada"
    at = selecionar_linha(abrir("pages/financeiro/contas_pagar.py"), "cp_tabela")
    assert list(at.dataframe[0].value["Status"]) == ["Quitada"]
    assert at.button(key="cp_baixar").disabled
    assert list(at.dataframe[1].value["Tipo"]) == ["Baixa"]


def test_aporte_pela_tela_de_contas_financeiras():
    from services import financeiro

    conta = financeiro.criar_conta({"nome": "Banco X", "tipo": "banco"}, USUARIO)
    at = abrir("pages/financeiro/contas_financeiras.py")
    at.button(key="cf_aporte").click().run()
    at.selectbox(key="ap_conta").set_value(conta)
    at.number_input(key="ap_valor").set_value(25000.0)
    at.text_input(key="ap_descricao").input("Saldo inicial")
    at.button(key="ap_salvar").click().run()
    assert not at.exception, at.exception
    assert not at.error, [e.value for e in at.error]

    at = selecionar_linha(abrir("pages/financeiro/contas_financeiras.py"), "contas_financeiras_tabela")
    assert list(at.dataframe[0].value["Saldo"]) == ["R$ 25.000,00"]
    assert list(at.dataframe[1].value["Saldo"]) == ["R$ 25.000,00"]  # extrato com saldo corrido


def test_despesa_pela_tela_e_fluxo_de_caixa():
    from services import financeiro

    caixa = financeiro.criar_conta({"nome": "Caixa", "tipo": "caixa"}, USUARIO)
    at = abrir("pages/financeiro/despesas.py")
    at.button(key="dp_nova").click().run()
    at.selectbox(key="dpf_categoria").set_value("utilidades")
    at.text_input(key="dpf_descricao").input("Conta de energia")
    at.text_input(key="dpf_favorecido").input("Neoenergia")
    at.number_input(key="dpf_valor").set_value(480.0)
    at.toggle(key="dpf_ja_paga").set_value(True).run()
    at.selectbox(key="dpf_conta").set_value(caixa)
    at.button(key="dpf_salvar").click().run()
    assert not at.exception, at.exception
    assert not at.error, [e.value for e in at.error]

    at = abrir("pages/financeiro/despesas.py")
    assert list(at.dataframe[0].value["Situação"]) == ["Quitada"]

    at = abrir("pages/financeiro/fluxo_caixa.py")
    assert not at.exception, at.exception
    assert at.metric[3].value == "R$ -480,00"  # saldo final
    assert list(at.dataframe[0].value["Saídas"]) == ["R$ 480,00"]
    at.segmented_control(key="fc_visao").set_value("previsto").run()
    assert not at.exception, at.exception
