"""Preparação do veículo (RN-09 a 14): serviços, peças, custo total e liberação para venda."""

from datetime import timedelta
from decimal import Decimal

import pytest

from services import acessorios, compras, estoque, financeiro, pessoas, preparacao, veiculos
from services.erros import RegraNegocioError
from tests.integracao.conftest import USUARIO
from tests.integracao.test_compras import HOJE, ONTEM, base, compra_veiculo, veiculo_da_compra  # noqa: F401


@pytest.fixture
def carro(conn, base):
    """Veículo em preparação com custo de aquisição 50.000."""
    id_ = compra_veiculo(base)
    return {**base, "compra": id_, "veiculo": veiculo_da_compra(conn, id_)["id"]}


@pytest.fixture
def oficina():
    return pessoas.criar("fornecedores", {"tipo": "oficina", "tipo_pessoa": "PJ", "nome": "Oficina do Zé",
                                          "documento": "45.723.174/0001-10"}, USUARIO)


def servico(carro, **kw):
    dados = {"veiculo_id": carro["veiculo"], "categoria": "mecanica", "descricao": "Troca de óleo", "valor": "400",
             **kw}
    return preparacao.salvar_servico(None, dados, USUARIO)


def custo(conn, veiculo_id):
    return conn.execute("SELECT * FROM vw_estoque_veiculos WHERE veiculo_id = %s", (veiculo_id,)).fetchone()


def status_veiculo(conn, veiculo_id):
    return conn.execute("SELECT status FROM veiculos WHERE id = %s", (veiculo_id,)).fetchone()["status"]


# ---------------------------------------------------------------- serviços


def test_servico_so_em_veiculo_em_preparacao(conn, base):
    ficha = veiculos.criar({"modelo_id": base["modelo"], "placa": "ABC1D23", "chassi": "9BWZZZ377VT004251",
                            "ano_fabricacao": 2020, "ano_modelo": 2021, "preco_venda": "60000"}, USUARIO)
    with pytest.raises(RegraNegocioError, match="Em preparação"):  # ficha 'cadastrado', fora do estoque
        preparacao.salvar_servico(None, {"veiculo_id": ficha, "categoria": "mecanica",
                                         "descricao": "Óleo", "valor": "100"}, USUARIO)


def test_servico_registrado_ja_concluido(conn, carro, oficina):
    id_ = servico(carro, fornecedor_id=oficina, ja_concluido=True, data_operacao=ONTEM)
    [s] = preparacao.detalhe(carro["veiculo"])["servicos"]
    assert (s["id"], s["status"]) == (id_, "concluido")
    historico = [h for h in preparacao.detalhe(carro["veiculo"])["historico_servicos"] if h["servico_id"] == id_]
    assert [(h["status_novo"], h["data_operacao"]) for h in historico] == [
        ("a_fazer", ONTEM), ("em_andamento", ONTEM), ("concluido", ONTEM)]
    [titulo] = preparacao.detalhe(carro["veiculo"])["contas_pagar"]
    assert titulo["valor"] == Decimal("400.00") and titulo["documento_id"] == id_
    preparacao.liberar_para_venda(carro["veiculo"], USUARIO)  # nada em aberto


def test_concluir_com_prestador_gera_conta_a_pagar(conn, carro, oficina):
    id_ = servico(carro, fornecedor_id=oficina, vencimento=HOJE + timedelta(days=10))
    preparacao.iniciar(id_, USUARIO)
    preparacao.concluir(id_, USUARIO)

    [titulo] = preparacao.detalhe(carro["veiculo"])["contas_pagar"]
    assert (titulo["favorecido"], titulo["valor"], titulo["origem"], titulo["vencimento"]) == (
        "Oficina do Zé", Decimal("400.00"), "servico_preparacao", HOJE + timedelta(days=10))
    assert custo(conn, carro["veiculo"])["custo_servicos"] == Decimal("400.00")
    historico = [h["status_novo"] for h in preparacao.detalhe(carro["veiculo"])["historico_servicos"]]
    assert historico == ["a_fazer", "em_andamento", "concluido"]


def test_equipe_propria_nao_gera_conta_a_pagar(conn, carro):
    id_ = servico(carro, valor="150")
    preparacao.iniciar(id_, USUARIO)
    preparacao.concluir(id_, USUARIO)
    assert preparacao.detalhe(carro["veiculo"])["contas_pagar"] == []
    assert custo(conn, carro["veiculo"])["custo_servicos"] == Decimal("150.00")  # entra no custo mesmo assim


def test_transicoes_invalidas(carro):
    id_ = servico(carro)
    with pytest.raises(RegraNegocioError, match="concluir"):
        preparacao.concluir(id_, USUARIO)  # precisa estar em andamento
    preparacao.iniciar(id_, USUARIO)
    preparacao.concluir(id_, USUARIO)
    with pytest.raises(RegraNegocioError, match="cancelar"):
        preparacao.cancelar_servico(id_, "desisti", USUARIO)
    with pytest.raises(RegraNegocioError, match="editar"):
        preparacao.salvar_servico(id_, {"categoria": "mecanica", "descricao": "Outro", "valor": "1"}, USUARIO)


def test_cancelar_servico_exige_motivo_e_nao_soma_custo(conn, carro):
    id_ = servico(carro)
    with pytest.raises(RegraNegocioError, match="Motivo"):
        preparacao.cancelar_servico(id_, "", USUARIO)
    preparacao.cancelar_servico(id_, "Não era necessário", USUARIO)
    assert custo(conn, carro["veiculo"])["custo_servicos"] == 0


def test_prestador_de_tipo_errado(carro):
    with pytest.raises(RegraNegocioError, match="prestador"):
        servico(carro, fornecedor_id=carro["vendedor"])  # vendedor particular não presta serviço


# ---------------------------------------------------------------- peças (RN-12)


@pytest.fixture
def tapete(base):
    id_ = acessorios.criar({"codigo": "TAP-01", "nome": "Tapete", "preco_venda": "150"}, USUARIO)
    compra = compras.registrar({
        "tipo": "acessorios", "fornecedor_id": base["loja"], "data_operacao": ONTEM,
        "itens": [{"acessorio_id": id_, "quantidade": 4, "custo_unitario": "25"}],
        "pagamentos": [{"forma": "pix", "valor": "100", "conta_financeira_id": base["caixa"]}]}, USUARIO)
    return id_


def test_peca_soma_no_custo_e_devolucao_estorna(conn, carro, tapete):
    peca = preparacao.usar_peca(carro["veiculo"], tapete, 2, USUARIO)
    assert estoque.saldo_acessorio(tapete)["saldo"] == 2
    c = custo(conn, carro["veiculo"])
    assert c["custo_pecas"] == Decimal("50.00") and c["custo_acumulado"] == Decimal("50050.00")

    preparacao.devolver_peca(peca, "Não serviu", USUARIO)
    assert estoque.saldo_acessorio(tapete)["saldo"] == 4
    assert custo(conn, carro["veiculo"])["custo_pecas"] == 0
    with pytest.raises(RegraNegocioError, match="já foi devolvida"):
        preparacao.devolver_peca(peca, "de novo", USUARIO)


def test_peca_sem_saldo_e_recusada_sem_deixar_rastro(conn, carro, tapete):
    with pytest.raises(RegraNegocioError, match="Saldo insuficiente"):
        preparacao.usar_peca(carro["veiculo"], tapete, 5, USUARIO)
    assert conn.execute("SELECT count(*) AS n FROM pecas_veiculo").fetchone()["n"] == 0


def test_custo_total_soma_aquisicao_servicos_e_pecas(conn, carro, tapete, oficina):
    id_ = servico(carro, fornecedor_id=oficina, valor="1000")
    preparacao.iniciar(id_, USUARIO)
    preparacao.concluir(id_, USUARIO)
    preparacao.usar_peca(carro["veiculo"], tapete, 1, USUARIO)
    c = custo(conn, carro["veiculo"])
    assert (c["custo_aquisicao"], c["custo_servicos"], c["custo_pecas"], c["custo_acumulado"]) == (
        Decimal("50000.00"), Decimal("1000.00"), Decimal("25.00"), Decimal("51025.00"))


# ---------------------------------------------------------------- liberação (RN-13)


def test_liberar_so_sem_servico_aberto(conn, carro):
    id_ = servico(carro)
    with pytest.raises(RegraNegocioError, match="1 serviço"):
        preparacao.liberar_para_venda(carro["veiculo"], USUARIO)
    preparacao.iniciar(id_, USUARIO)
    preparacao.concluir(id_, USUARIO)
    preparacao.liberar_para_venda(carro["veiculo"], USUARIO)
    assert status_veiculo(conn, carro["veiculo"]) == "disponivel"
    with pytest.raises(RegraNegocioError, match="Em preparação"):
        servico(carro)  # disponível não recebe serviço

    preparacao.voltar_para_preparacao(carro["veiculo"], "Barulho na suspensão", USUARIO)
    assert status_veiculo(conn, carro["veiculo"]) == "em_preparacao"


def test_cancelar_compra_com_preparacao_e_bloqueado(carro):
    servico(carro)
    with pytest.raises(RegraNegocioError, match="preparação"):
        compras.cancelar(carro["compra"], "Desistência", USUARIO)


def test_cancelar_compra_com_servico_cancelado_e_permitido(conn, carro):
    preparacao.cancelar_servico(servico(carro), "Não precisa", USUARIO)
    compras.cancelar(carro["compra"], "Desistência", USUARIO)
    assert status_veiculo(conn, carro["veiculo"]) == "cadastrado"
    assert financeiro.listar_contas_pagar(status="aberta") == []
