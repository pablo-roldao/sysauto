"""Jornada completa pelos services, conferindo estoque, custo, títulos e saldos no fim:
aporte → compra de veículo e de acessórios → serviço de oficina e peça → liberação →
orçamento com sinal → venda com troca e financiamento → baixas."""

from datetime import timedelta
from decimal import Decimal

from services import acessorios, compras, estoque, financeiro, pessoas, preparacao, vendas
from tests.integracao.conftest import USUARIO
from tests.integracao.test_compras import HOJE, base, compra_veiculo, saldo_conta, veiculo_da_compra  # noqa: F401


def test_compra_preparacao_venda_e_baixas(conn, base):
    caixa, banco = base["caixa"], base["banco"]
    d = lambda dias: HOJE - timedelta(days=dias)  # noqa: E731

    # 1. saldo inicial: banco 100.000, caixa 5.000
    financeiro.registrar_aporte(banco, "100000", "Saldo inicial", USUARIO, d(30))
    financeiro.registrar_aporte(caixa, "5000", "Saldo inicial", USUARIO, d(30))

    # 2. compra do carro (50.000 no PIX pelo banco) e de 4 tapetes a 25 (100 pelo caixa)
    compra = compra_veiculo(base, valor="50000", data=d(20),
                            pagamentos=[{"forma": "pix", "valor": "50000", "conta_financeira_id": banco}])
    compras.aprovar(compra, USUARIO)
    carro = veiculo_da_compra(conn, compra)["id"]
    tapete = acessorios.criar({"codigo": "TAP-01", "nome": "Tapete", "preco_venda": "150"}, USUARIO)
    compra_tapetes = compras.salvar_rascunho(None, {
        "tipo": "acessorios", "fornecedor_id": base["loja"], "data_operacao": d(20),
        "itens": [{"acessorio_id": tapete, "quantidade": 4, "custo_unitario": "25"}],
        "pagamentos": [{"forma": "dinheiro", "valor": "100", "conta_financeira_id": caixa}]}, USUARIO)
    compras.aprovar(compra_tapetes, USUARIO)

    # 3. preparação: oficina de 1.000 (gera conta a pagar) e 1 tapete aplicado no carro
    oficina = pessoas.criar("fornecedores", {"tipo": "oficina", "tipo_pessoa": "PJ", "nome": "Oficina do Zé",
                                             "documento": "45.723.174/0001-10"}, USUARIO)
    servico = preparacao.salvar_servico(None, {"veiculo_id": carro, "categoria": "funilaria",
                                               "descricao": "Martelinho de ouro", "valor": "1000",
                                               "fornecedor_id": oficina, "data_operacao": d(15)}, USUARIO)
    preparacao.iniciar(servico, USUARIO, d(15))
    preparacao.concluir(servico, USUARIO, d(12))
    preparacao.usar_peca(carro, tapete, 1, USUARIO, d(12))

    # 4. liberação
    preparacao.liberar_para_venda(carro, USUARIO, d(10))

    # 5. orçamento de 60.000 + 1 tapete a 150 = 60.150, com sinal de 2.000 em dinheiro
    cliente = pessoas.criar("clientes", {"tipo_pessoa": "PF", "nome": "Maria Cliente",
                                         "documento": "111.444.777-35"}, USUARIO)
    vendedor = pessoas.criar("vendedores", {"nome": "Carlos Vendas", "cpf": "390.533.447-05"}, USUARIO)
    financeira = pessoas.criar("fornecedores", {"tipo": "financeira", "tipo_pessoa": "PJ", "nome": "Banco Fin",
                                                "documento": "60.701.190/0001-04"}, USUARIO)
    conn.execute("INSERT INTO usuarios (email, nome, perfil, usuario_email) VALUES (%s, 'Admin', 'admin', %s)",
                 (USUARIO, USUARIO))
    usado = {"modelo_id": base["modelo"], "placa": "GHI7J89", "chassi": "9BWZZZ377VT004253",
             "ano_fabricacao": 2015, "ano_modelo": 2015, "preco_venda": "22000"}
    venda = vendas.salvar_orcamento(None, {
        "cliente_id": cliente, "vendedor_id": vendedor, "data_operacao": d(5), "validade_dias": 10,
        "itens": [{"veiculo_id": carro, "preco_unitario": "60000"},
                  {"acessorio_id": tapete, "quantidade": 1, "preco_unitario": "150"}],
        "pagamentos": [
            {"forma": "financiamento", "valor": "40000", "fornecedor_id": financeira, "percentual_retorno": "2",
             "primeiro_vencimento": HOJE + timedelta(days=30)},
            {"forma": "troca", "valor": "15000", "veiculo_novo": usado},
            {"forma": "pix", "valor": "3150", "conta_financeira_id": banco},
        ]}, USUARIO)
    vendas.registrar_sinal(venda, {"forma": "dinheiro", "valor": "2000", "conta_financeira_id": caixa,
                                   "data_operacao": d(5)}, USUARIO)

    # 6. venda aprovada
    vendas.aprovar(venda, USUARIO, d(2))

    # 7. baixas: paga a oficina, recebe o financiamento e o retorno (tudo no banco)
    [conta_oficina] = preparacao.detalhe(carro)["contas_pagar"]
    financeiro.baixar_conta_pagar(conta_oficina["id"], conta_oficina["valor"], banco, USUARIO, d(1))
    detalhe = vendas.detalhe(venda)
    for titulo in detalhe["contas_receber"]:
        financeiro.baixar_conta_receber(titulo["id"], titulo["valor"], banco, USUARIO)

    # ---------------------------------------------------------------- conferência
    # estoque: carro vendido, usado da troca em preparação com custo = valor de troca, 2 tapetes a 25
    assert conn.execute("SELECT status FROM veiculos WHERE id = %s", (carro,)).fetchone()["status"] == "vendido"
    [troca] = [p for p in detalhe["pagamentos"] if p["forma"] == "troca"]
    custo_usado = conn.execute("SELECT * FROM vw_estoque_veiculos WHERE veiculo_id = %s",
                               (troca["veiculo_id"],)).fetchone()
    assert (troca["troca_status"], custo_usado["saldo"], custo_usado["custo_acumulado"]) == (
        "em_preparacao", 1, Decimal("15000.00"))
    saldo_tapete = estoque.saldo_acessorio(tapete)
    assert (saldo_tapete["saldo"], saldo_tapete["custo_medio"]) == (2, Decimal("25.00"))

    # custo total do carro vendido = 50.000 + 1.000 + 25; margem = 60.000 − 51.025
    custo = conn.execute("SELECT * FROM vw_estoque_veiculos WHERE veiculo_id = %s", (carro,)).fetchone()
    assert (custo["saldo"], custo["custo_acumulado"]) == (0, Decimal("51025.00"))
    [item_carro] = [i for i in detalhe["itens"] if i["veiculo_id"]]
    assert item_carro["margem"] == Decimal("8975.00")

    # títulos: oficina, financiamento (40.000) e retorno (800), todos quitados
    receber = {t["origem"]: t for t in financeiro.listar_contas_receber()}
    assert {o: (t["valor"], t["status"]) for o, t in receber.items()} == {
        "venda_financiamento": (Decimal("40000.00"), "quitada"),
        "retorno_financiamento": (Decimal("800.00"), "quitada")}
    assert [(t["origem"], t["status"]) for t in financeiro.listar_contas_pagar()] == [
        ("servico_preparacao", "quitada")]

    # saldos: caixa 5.000 − 100 + 2.000 = 6.900
    #         banco 100.000 − 50.000 + 3.150 − 1.000 + 40.000 + 800 = 92.950
    assert saldo_conta(conn, caixa) == Decimal("6900.00")
    assert saldo_conta(conn, banco) == Decimal("92950.00")
