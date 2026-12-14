"""Seed de demonstração (scripts/seed_demo.py): cenário pronto para testar cada tela,
identificável pelo usuario_email e protegido contra carga dupla."""

from collections import Counter
from datetime import timedelta

import pytest

from scripts import seed_demo
from services import compras, financeiro, preparacao, vendas
from tests.integracao.conftest import USUARIO

TABELAS_COM_USUARIO = ("clientes", "fornecedores", "vendedores", "veiculos", "acessorios", "contas_financeiras",
                       "compras", "compra_pagamentos", "movimentacoes_estoque", "movimentacoes_financeiras",
                       "contas_pagar", "contas_receber", "baixas", "servicos_preparacao", "vendas",
                       "venda_itens", "venda_pagamentos", "despesas", "operacoes_caixa",
                       "veiculo_status_historico", "compra_status_historico", "venda_status_historico",
                       "servico_status_historico")


@pytest.fixture
def seed(banco_url):
    return seed_demo.carregar()


def contar(conn, tabela):
    return conn.execute(f"SELECT count(*) AS n FROM {tabela}").fetchone()["n"]


def test_cenario_deixa_cada_etapa_pronta(conn, seed):
    status = Counter(r["status"] for r in conn.execute("SELECT status FROM veiculos"))
    # em preparação: Gol 2014, T-Cross, Mobi, Tracker e Creta; cadastrados: Gol 2016 (cancelada) e Yaris
    assert status == {"vendido": 2, "em_preparacao": 5, "disponivel": 2, "reservado": 1, "cadastrado": 2}

    assert sorted(c["status"] for c in compras.listar()) == ["aprovada"] * 10 + ["cancelada"]
    prontos = {v["id"] for v in preparacao.veiculos("em_preparacao") if v["servicos_abertos"] == 0}
    assert prontos == {seed["mobi"], seed["tracker"], seed["creta"]}

    corolla = vendas.detalhe(seed["orcamento_corolla"])["venda"]
    assert corolla["status"] == "orcamento" and corolla["sinal"] == 5000
    assert corolla["valido_ate"] >= seed_demo.HOJE + timedelta(days=30)

    servicos = Counter(s["status"] for s in preparacao.detalhe(seed["tcross"])["servicos"])
    assert servicos == {"em_andamento": 1, "a_fazer": 1}
    assert [s["status"] for s in preparacao.detalhe(seed["gol14"])["servicos"]] == ["a_fazer"]

    pagar = Counter(t["status"] for t in financeiro.listar_contas_pagar())
    receber = Counter(t["status"] for t in financeiro.listar_contas_receber())
    assert pagar["aberta"] >= 4 and pagar["quitada"] >= 3
    assert receber["aberta"] >= 6 and receber["quitada"] == 1

    saldos = {r["id"]: r["saldo"] for r in conn.execute("SELECT id, saldo FROM vw_saldo_contas_financeiras")}
    assert saldos[seed["caixa"]] > 0 and saldos[seed["banco"]] > 0


def test_todo_registro_e_identificavel(conn, seed):
    for tabela in TABELAS_COM_USUARIO:
        emails = {r["usuario_email"] for r in conn.execute(f"SELECT DISTINCT usuario_email FROM {tabela}")}
        assert emails == {seed_demo.USUARIO}, tabela
    observacoes = {r["observacoes"] for r in conn.execute(
        "SELECT observacoes FROM compras UNION SELECT observacoes FROM vendas")}
    assert observacoes == {seed_demo.OBS}


def test_passos_do_professor_funcionam_depois_do_seed(conn, seed):
    conn.execute("INSERT INTO usuarios (email, nome, perfil, usuario_email) VALUES (%s, 'Prof', 'admin', %s)",
                 (USUARIO, USUARIO))
    preparacao.salvar_servico(None, {"veiculo_id": seed["tracker"], "categoria": "estetica", "descricao": "Lavagem",
                                     "valor": "200", "ja_concluido": True}, USUARIO)
    preparacao.liberar_para_venda(seed["tracker"], USUARIO)
    preparacao.liberar_para_venda(seed["mobi"], USUARIO)
    vendas.aprovar(seed["orcamento_corolla"], USUARIO)
    status = {r["id"]: r["status"] for r in conn.execute("SELECT id, status FROM veiculos")}
    assert status[seed["mobi"]] == status[seed["tracker"]] == "disponivel" and status[seed["corolla"]] == "vendido"


def test_sem_confirmar_nao_grava(conn, banco_url, capsys):
    assert seed_demo.main([]) == 0
    assert contar(conn, "fornecedores") == 0 and contar(conn, "veiculos") == 0
    assert "Nada foi gravado" in capsys.readouterr().out


def test_segunda_carga_e_recusada(conn, banco_url, capsys):
    assert seed_demo.main(["--confirmar"]) == 0
    antes = {t: contar(conn, t) for t in ("veiculos", "compras", "movimentacoes_financeiras")}
    assert seed_demo.main(["--confirmar"]) == 1
    assert "já foram carregados" in capsys.readouterr().out
    assert {t: contar(conn, t) for t in antes} == antes


def test_conflito_com_dado_existente_impede_a_carga(conn, banco_url, capsys):
    financeiro.criar_conta({"nome": "Caixa da loja", "tipo": "caixa"}, USUARIO)
    assert seed_demo.main(["--confirmar"]) == 1
    saida = capsys.readouterr().out
    assert "conta financeira Caixa da loja" in saida
    assert contar(conn, "fornecedores") == 0


def test_saida_nao_mostra_a_url(banco_url, capsys):
    seed_demo.main([])
    assert banco_url not in capsys.readouterr().out


def test_telas_abrem_com_o_cenario(seed):
    from tests.integracao.test_telas import PAGINAS, abrir

    for pagina in PAGINAS:
        at = abrir(pagina)
        assert not at.exception, (pagina, at.exception)

    compras_tela = abrir("pages/compras/compras.py").dataframe[0].value
    assert set(compras_tela["Status"]) == {"Aprovada", "Cancelada"}  # sem rascunho
    vendas_tela = abrir("pages/vendas/vendas.py").dataframe[0].value
    assert len(vendas_tela) == 4  # Argo, Onix, HB20 (recusada) e Corolla (orçamento)
    assert list(vendas_tela["Ação"]).count(":material/check_circle: Fechar venda") == 1  # o Corolla
    prep_tela = abrir("pages/preparacao/preparacao.py").dataframe[0].value
    assert list(prep_tela["Pronto para venda"]).count("Sim") == 3  # Mobi, Tracker e Creta
    receber_tela = abrir("pages/financeiro/contas_receber.py").dataframe[0].value
    assert len(receber_tela) >= 1  # começa nos títulos em aberto
    inicio = abrir("pages/inicio.py")
    assert not any(s.value == "Primeiros passos" for s in inicio.subheader)  # ciclo completo: só pendências
    assert any("pronto(s) para liberar" in m.value for m in inicio.markdown)
