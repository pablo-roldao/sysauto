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
    return compras.registrar({
        "tipo": "veiculo", "fornecedor_id": vendedor, "valor_veiculo": "40000",
        "veiculo_novo": {"modelo_id": modelo, "placa": "ABC1D23", "chassi": "9BWZZZ377VT004251",
                         "ano_fabricacao": 2020, "ano_modelo": 2020, "preco_venda": "50000"},
        "pagamentos": [{"forma": "pix", "valor": "39000", "conta_financeira_id": caixa}],
        "debitos": [{"tipo": "ipva", "credor": "DETRAN-PE", "valor": "1000", "descontado": True}],
    }, USUARIO)


def test_inicio_vazio_mostra_primeiros_passos():
    at = abrir("pages/inicio.py")
    assert not at.exception, at.exception
    assert any(s.value == "Primeiros passos" for s in at.subheader)
    assert any("Nada pendente" in s.value for s in at.success)


def test_inicio_lista_pendencias_conforme_o_perfil():
    _compra_aprovada()  # carro em preparação sem serviço + IPVA a pagar
    at = abrir("pages/inicio.py")
    rotulos = {m.label for m in at.metric}
    assert "Preparação" in rotulos and "Contas a pagar" in rotulos
    assert any("pronto(s) para liberar" in m.value for m in at.markdown)
    vendedor = abrir("pages/inicio.py", perfil="vendedor")
    assert "Preparação" not in {m.label for m in vendedor.metric}  # RN-30: só o que o perfil acessa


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


def test_rascunho_antigo_recusado_pela_tela(conn):
    from services import compras
    from tests.integracao.test_compras import rascunho_antigo

    _compra_aprovada()
    base = {"vendedor": conn.execute("SELECT id FROM fornecedores").fetchone()["id"],
            "caixa": conn.execute("SELECT id FROM contas_financeiras").fetchone()["id"],
            "modelo": conn.execute("SELECT id FROM modelos").fetchone()["id"]}
    id_ = rascunho_antigo(conn, base, com_pagamento=False, placa="TST9Z99", chassi="9BWZZZ377VT004252")
    at = abrir("pages/compras/compras.py")
    assert any("rascunho" in w.value for w in at.warning)
    linha = [c["id"] for c in compras.listar()].index(id_)
    at.session_state["cp_acao"] = {"linha": linha, "rotulo": "Aprovar"}
    at.run()
    at.text_input(key="cp_motivo_recusa").input("Rascunho de teste")
    at.button(key="cp_conf_recusar").click().run()
    assert not at.exception, at.exception
    assert not at.error, [e.value for e in at.error]
    assert compras.detalhe(id_)["compra"]["status"] == "recusada"
    assert not any("rascunho" in w.value for w in at.warning)


def test_compra_de_veiculo_do_zero_num_formulario_so(conn):
    """O caminho em que o professor travou, com o banco vazio: vendedor, marca e modelo, ficha,
    valor e conta financeira cadastrados no próprio formulário, e a compra registrada já
    aprovada (o carro vai direto para Preparação)."""
    at = abrir("pages/compras/compras.py")
    at.button(key="cp_nova_veiculo").click().run()
    at.text_input(key="rv_nome").input("João Vendedor")
    at.text_input(key="rv_cpf").input("529.982.247-25")
    at.button(key="rv_cadastrar").click().run()
    assert not at.error, [e.value for e in at.error]
    vendedor = conn.execute("SELECT id FROM fornecedores").fetchone()["id"]
    assert at.selectbox(key="cpf_fornecedor").value == vendedor

    at.text_input(key="cv_rm_nome_marca").input("Fiat")
    at.text_input(key="cv_rm_modelo").input("Argo")
    at.button(key="cv_rm_salvar").click().run()
    assert not at.error, [e.value for e in at.error]
    assert at.selectbox(key="cv_modelo").value is not None

    at.text_input(key="cv_placa").input("ABC1D23")
    at.text_input(key="cv_chassi").input("9BWZZZ377VT004251")
    at.text_input(key="cv_preco").input("50000")
    at.number_input(key="cpf_valor").set_value(40000.0).run()
    assert any(m.value == "R$ 40.000,00" for m in at.metric)  # o valor do pagamento acompanha o da compra
    at.text_input(key="cpf_pag_nova_conta_nome").input("Caixa da loja")
    at.button(key="cpf_pag_nova_conta_cadastrar").click().run()
    assert not at.error, [e.value for e in at.error]
    assert at.selectbox(key="cpf_pag_0_conta_dinheiro_1").value is not None  # a única conta já vem escolhida

    at.button(key="cpf_salvar").click().run()
    assert not at.exception, at.exception
    assert not at.error, [e.value for e in at.error]
    [compra] = conn.execute("SELECT status, valor_veiculo FROM compras").fetchall()
    assert compra == {"status": "aprovada", "valor_veiculo": 40000}
    assert conn.execute("SELECT status FROM veiculos").fetchone()["status"] == "em_preparacao"
    assert any("próximo passo" in s.value for s in at.success)  # com o atalho para a Preparação


def test_fluxo_de_compra_de_acessorios_pela_tela():
    """Itens em linhas e pagamento parcelado e PIX (o último bloco recebe o restante)."""
    from services import acessorios, compras, estoque, financeiro

    tapete = acessorios.criar({"codigo": "TAP-01", "nome": "Tapete", "preco_venda": "150"}, USUARIO)
    loja = pessoas.criar("fornecedores", {"tipo": "acessorios", "tipo_pessoa": "PJ", "nome": "Auto Peças",
                                          "documento": "11.222.333/0001-81"}, USUARIO)
    financeiro.criar_conta({"nome": "Caixa", "tipo": "caixa"}, USUARIO)

    at = abrir("pages/compras/compras.py")
    at.button(key="cp_nova_acessorios").click().run()
    assert at.selectbox(key="cpf_fornecedor").value == loja  # único fornecedor já vem escolhido
    at.button(key="cpf_itens_adicionar").click().run()
    at.selectbox(key="cpf_itens_0_acessorio").select(tapete).run()
    at.number_input(key="cpf_itens_0_qtd").set_value(10)
    at.number_input(key=f"cpf_itens_0_preco_{tapete}").set_value(12.5).run()
    at.selectbox(key="cpf_pag_0_forma").select("parcelado")
    at.button(key="cpf_pag_adicionar").click().run()
    at.number_input(key="cpf_pag_0_valor").set_value(100.0)
    at.selectbox(key="cpf_pag_1_forma").select("pix").run()
    at.button(key="cpf_salvar").click().run()
    assert not at.exception, at.exception
    assert not at.error, [e.value for e in at.error]

    [compra] = compras.listar()
    assert compra["status"] == "aprovada" and compra["valor_bruto"] == 125
    assert estoque.saldo_acessorio(tapete)["saldo"] == 10
    assert [t["valor"] for t in financeiro.listar_contas_pagar()] == [100]  # o PIX de 25 saiu do caixa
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


def test_venda_fechada_num_formulario_com_cliente_novo(conn):
    """Nova venda → cliente cadastrado no próprio formulário → PIX na única conta → Fechar venda."""
    from services import vendas

    veiculo = _carro_disponivel()
    pessoas.criar("vendedores", {"nome": "Carlos Vendas", "cpf": "390.533.447-05"}, USUARIO)

    at = abrir("pages/vendas/vendas.py")
    at.button(key="vd_novo").click().run()
    assert at.selectbox(key="vdf_vendedor").value is not None  # único vendedor já vem escolhido
    at.text_input(key="rc_nome").input("Maria Cliente")
    at.text_input(key="rc_doc").input("111.444.777-35")
    at.button(key="rc_cadastrar").click().run()
    assert not at.error, [e.value for e in at.error]
    assert at.selectbox(key="vdf_cliente").value is not None
    at.multiselect(key="vdf_veiculos").select(veiculo).run()
    assert at.number_input(key=f"vdf_preco_{veiculo}").value == 50000.0  # preço anunciado sugerido
    assert any(m.value == "R$ 50.000,00" for m in at.metric)
    at.selectbox(key="vdf_pag_0_forma").select("pix").run()
    at.button(key="vdf_fechar").click().run()
    assert not at.exception, at.exception
    assert not at.error, [e.value for e in at.error]

    [venda] = vendas.listar()
    assert venda["situacao"] == "aprovada" and venda["total"] == 50000
    assert veiculos.obter(veiculo)["status"] == "vendido"
    assert list(at.dataframe[0].value["Situação"]) == ["Aprovada"]
    assert at.get("download_button"), "o recibo aparece logo depois de fechar"


def test_venda_abaixo_do_custo_bloqueada_para_vendedor():
    veiculo = _carro_disponivel()
    pessoas.criar("clientes", {"tipo_pessoa": "PF", "nome": "Maria Cliente", "documento": "111.444.777-35"}, USUARIO)
    pessoas.criar("vendedores", {"nome": "Carlos Vendas", "cpf": "390.533.447-05"}, USUARIO)
    at = abrir("pages/vendas/vendas.py", perfil="vendedor")
    at.button(key="vd_novo").click().run()
    at.multiselect(key="vdf_veiculos").select(veiculo).run()
    at.number_input(key=f"vdf_preco_{veiculo}").set_value(30000.0).run()
    assert at.button(key="vdf_fechar").disabled
    assert any("RN-34" in e.value for e in at.error)


def test_orcamento_vira_venda_pelo_botao_da_linha():
    from services import vendas

    veiculo = _carro_disponivel()
    cliente = pessoas.criar("clientes", {"tipo_pessoa": "PF", "nome": "Maria Cliente",
                                         "documento": "111.444.777-35"}, USUARIO)
    pessoas.criar("vendedores", {"nome": "Carlos Vendas", "cpf": "390.533.447-05"}, USUARIO)

    at = abrir("pages/vendas/vendas.py")
    at.button(key="vd_novo").click().run()
    at.selectbox(key="vdf_cliente").select(cliente)
    at.multiselect(key="vdf_veiculos").select(veiculo).run()
    at.selectbox(key="vdf_pag_0_forma").select("pix").run()
    at.number_input(key="vdf_validade").set_value(10)
    at.button(key="vdf_orcamento").click().run()
    assert not at.exception, at.exception
    assert not at.error, [e.value for e in at.error]
    [venda] = vendas.listar()
    assert venda["situacao"] == "orcamento"
    assert veiculos.obter(veiculo)["status"] == "reservado"

    at.session_state["vd_acao"] = {"linha": 0, "rotulo": "Fechar venda"}  # clique no botão da linha
    at.run()
    assert at.table or at.dataframe  # margem por veículo no diálogo
    at.button(key="vda_conf_aprovar").click().run()
    assert not at.exception, at.exception
    assert not at.error, [e.value for e in at.error]
    assert vendas.detalhe(venda["id"])["venda"]["status"] == "aprovada"
    assert veiculos.obter(veiculo)["status"] == "vendido"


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


def test_preparacao_guiada_ate_liberar_pela_linha():
    """Serviço registrado já feito (toggle) → veículo pronto → "Liberar para venda" na linha."""
    from services import preparacao

    _compra_aprovada()
    at = abrir("pages/preparacao/preparacao.py")  # um carro só: o painel já abre
    assert list(at.dataframe[0].value["Pronto para venda"]) == ["Sim"]
    at.button(key="prep_novo_servico").click().run()
    at.text_input(key="srv_descricao").input("Polimento")
    at.number_input(key="srv_valor").set_value(300.0)
    at.toggle(key="srv_ja_feito").set_value(True).run()
    at.button(key="srv_salvar").click().run()
    assert not at.exception, at.exception
    assert not at.error, [e.value for e in at.error]
    [veiculo] = preparacao.veiculos()
    assert veiculo["servicos_abertos"] == 0 and veiculo["custo_servicos"] == 300

    at.session_state["prep_acao"] = {"linha": 0, "rotulo": "Liberar para venda"}
    at.run()
    assert not at.exception, at.exception
    assert veiculos.obter(veiculo["id"])["status"] == "disponivel"
    assert any("Vendas" in s.value for s in at.success)


def test_iniciar_e_concluir_servico_pela_linha():
    from services import preparacao

    _compra_aprovada()
    [veiculo] = preparacao.veiculos()
    preparacao.salvar_servico(None, {"veiculo_id": veiculo["id"], "categoria": "mecanica", "descricao": "Freios",
                                     "valor": "200"}, USUARIO)
    at = abrir("pages/preparacao/preparacao.py")
    assert list(at.dataframe[0].value["Pronto para venda"]) == ["Não (1 serviço(s) em aberto)"]
    at.session_state["prep_servicos_acao"] = {"linha": 0, "rotulo": "Iniciar"}
    at.run()
    at.session_state["prep_servicos_acao"] = {"linha": 0, "rotulo": "Concluir"}
    at.run()
    at.button(key="srv_conf_concluir").click().run()
    assert not at.exception, at.exception
    assert not at.error, [e.value for e in at.error]
    assert preparacao.veiculos()[0]["servicos_abertos"] == 0
    assert not at.button(key="prep_liberar").disabled


# ---------------------------------------------------------------- financeiro


def test_baixa_pela_tela_de_contas_a_pagar():
    """"Pagar" na linha → conta única já escolhida e valor no saldo → quitada; estorno na linha da baixa."""
    from services import financeiro

    _compra_aprovada()  # gera a conta a pagar do IPVA (1.000 ao DETRAN-PE)
    at = abrir("pages/financeiro/contas_pagar.py")
    at.session_state["cp_acao"] = {"linha": 0, "rotulo": "Pagar"}
    at.run()
    assert at.number_input(key="cpb_valor").value == 1000.0  # começa no saldo
    assert at.selectbox(key="cpb_conta").value is not None  # a única conta já vem escolhida
    at.button(key="cpb_salvar").click().run()
    assert not at.exception, at.exception
    assert not at.error, [e.value for e in at.error]

    [titulo] = financeiro.listar_contas_pagar()
    assert titulo["status"] == "quitada"
    at = abrir("pages/financeiro/contas_pagar.py")
    assert not at.dataframe  # o filtro começa em "Em aberto"
    at.selectbox(key="cp_status").select("").run()
    at = selecionar_linha(at, "cp_tabela")
    assert list(at.dataframe[0].value["Status"]) == ["Quitada"]
    assert "cp_baixar" not in {b.key for b in at.button}
    assert list(at.dataframe[1].value["Tipo"]) == ["Baixa"]

    at.session_state["cp_baixas_acao"] = {"linha": 0, "rotulo": "Estornar"}
    at.run()
    at.text_input(key="cpe_motivo").input("Pago em duplicidade")
    at.button(key="cpe_conf").click().run()
    assert not at.exception, at.exception
    assert not at.error, [e.value for e in at.error]
    assert financeiro.listar_contas_pagar()[0]["status"] in ("aberta", "vencida")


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
