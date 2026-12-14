"""Painel da tela inicial (pendências por perfil) e o script que aprova rascunhos antigos."""

from scripts import aprovar_rascunhos, seed_demo
from services import compras, painel
from tests.integracao.test_compras import base, rascunho_antigo  # noqa: F401


def por_texto(itens):
    return {i["texto"]: i for i in itens}


def test_banco_vazio_nao_tem_pendencias_e_mostra_os_primeiros_passos(banco_url):
    assert painel.pendencias("admin") == []
    passos = painel.primeiros_passos()
    assert [p["pagina"] for p in passos] == ["contas_financeiras", "compras", "preparacao", "vendas", "contas_receber"]
    assert not any(p["feito"] for p in passos)


def test_pendencias_do_cenario_de_demonstracao(banco_url):
    seed_demo.carregar()
    itens = por_texto(painel.pendencias("admin"))
    prontos = itens["veículo(s) sem serviço aberto, pronto(s) para liberar para venda"]
    assert (prontos["pagina"], prontos["quantidade"]) == ("preparacao", 3)  # Mobi, Tracker e Creta
    assert itens["orçamento(s) aberto(s) para fechar a venda"]["quantidade"] == 1
    assert itens["conta(s) a receber vencida(s)"]["extra"] == 900  # retorno da financeira do Argo
    assert [p["feito"] for p in painel.primeiros_passos()][:4] == [True, True, True, True]


def test_cada_perfil_ve_so_as_pendencias_das_suas_telas(banco_url):
    seed_demo.carregar()
    vendedor = {i["pagina"] for i in painel.pendencias("vendedor")}
    assert "vendas" in vendedor and vendedor <= {"vendas", "acessorios"}
    assert "preparacao" in {i["pagina"] for i in painel.pendencias("preparacao")}
    assert {i["pagina"] for i in painel.pendencias("preparacao")} <= {"preparacao", "acessorios"}
    assert {i["pagina"] for i in painel.pendencias("financeiro")} <= {"compras", "contas_pagar", "contas_receber",
                                                                       "acessorios"}


def test_aprovar_rascunhos_lista_e_depois_aprova(conn, base, capsys):  # noqa: F811
    id_ = rascunho_antigo(conn, base)
    assert aprovar_rascunhos.main([]) == 0
    assert "Nada foi gravado" in capsys.readouterr().out
    assert compras.detalhe(id_)["compra"]["status"] == "rascunho"
    assert painel.pendencias("admin")[0]["pagina"] == "compras"

    assert aprovar_rascunhos.main(["--confirmar"]) == 0
    assert f"Aprovada: #{id_}" in capsys.readouterr().out
    assert compras.detalhe(id_)["compra"]["status"] == "aprovada"
    assert aprovar_rascunhos.main([]) == 0
    assert "Nenhuma compra em rascunho" in capsys.readouterr().out


def test_aprovar_rascunhos_recusa_o_que_nao_fecha(conn, base, capsys):  # noqa: F811
    bom = rascunho_antigo(conn, base)
    teste = rascunho_antigo(conn, base, valor="17500", com_pagamento=False, placa="TST9Z99",
                            chassi="9BWZZZ377VT004252")
    assert aprovar_rascunhos.main(["--confirmar"]) == 1
    saida = capsys.readouterr().out
    assert f"Aprovada: #{bom}" in saida and f"Não aprovada: #{teste}" in saida and "--recusar" in saida

    assert aprovar_rascunhos.main(["--recusar", str(teste), "--motivo", "Rascunho de teste"]) == 0
    assert "Nada foi gravado" in capsys.readouterr().out
    assert compras.detalhe(teste)["compra"]["status"] == "rascunho"
    assert aprovar_rascunhos.main(["--recusar", str(teste), "--confirmar"]) == 1  # sem motivo
    assert "Motivo" in capsys.readouterr().out
    assert aprovar_rascunhos.main(["--recusar", str(teste), "--motivo", "Rascunho de teste", "--confirmar"]) == 0
    assert f"Recusada: #{teste}" in capsys.readouterr().out
    assert compras.detalhe(teste)["compra"]["status"] == "recusada"
    assert all(p["pagina"] != "compras" for p in painel.pendencias("admin"))
