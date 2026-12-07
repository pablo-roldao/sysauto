from decimal import Decimal

import pytest

from core.migrate import migrar
from services import acessorios, marcas_modelos, pessoas, usuarios, veiculos
from services.erros import RegraNegocioError
from tests.integracao.conftest import USUARIO

CPF = "529.982.247-25"
CPF2 = "111.444.777-35"
CNPJ = "11.222.333/0001-81"


def test_migrations_idempotentes(banco_url):
    assert migrar(banco_url, saida=lambda _: None) == []


# ---------- pessoas ----------

def test_cliente_crud_completo(conn):
    id_ = pessoas.criar("clientes", {"tipo_pessoa": "PF", "nome": "Ana Souza", "documento": CPF,
                                     "email": "Ana@Mail.com", "uf": "pe"}, USUARIO)
    linha = conn.execute("SELECT * FROM clientes WHERE id = %s", (id_,)).fetchone()
    assert linha["documento"] == "52998224725"
    assert linha["email"] == "ana@mail.com" and linha["uf"] == "PE"
    assert linha["usuario_email"] == USUARIO and linha["created_at"] is not None

    pessoas.editar("clientes", id_, {"tipo_pessoa": "PF", "nome": "Ana S. Lima", "documento": CPF}, "outro@x.com")
    linha = conn.execute("SELECT * FROM clientes WHERE id = %s", (id_,)).fetchone()
    assert linha["nome"] == "Ana S. Lima" and linha["updated_por"] == "outro@x.com"

    assert [c["id"] for c in pessoas.listar("clientes", "lima")] == [id_]
    assert pessoas.listar("clientes", "inexistente") == []

    assert pessoas.excluir("clientes", id_, USUARIO) == "excluido"
    assert conn.execute("SELECT count(*) AS n FROM clientes").fetchone()["n"] == 0


def test_documento_duplicado_e_invalido(conn):
    pessoas.criar("clientes", {"tipo_pessoa": "PF", "nome": "A", "documento": CPF}, USUARIO)
    with pytest.raises(RegraNegocioError, match="Já existe um cliente"):
        pessoas.criar("clientes", {"tipo_pessoa": "PF", "nome": "B", "documento": "52998224725"}, USUARIO)
    with pytest.raises(RegraNegocioError, match="CNPJ inválido"):
        pessoas.criar("clientes", {"tipo_pessoa": "PJ", "nome": "C", "documento": CPF}, USUARIO)


def test_operacao_sem_usuario_e_recusada():
    with pytest.raises(RegraNegocioError, match="Usuário"):
        pessoas.criar("clientes", {"tipo_pessoa": "PF", "nome": "A", "documento": CPF}, "")


def test_fornecedor_tipos_e_filtro():
    pessoas.criar("fornecedores", {"tipo": "oficina", "tipo_pessoa": "PJ", "nome": "Oficina X",
                                   "documento": CNPJ}, USUARIO)
    pessoas.criar("fornecedores", {"tipo": "vendedor_particular", "tipo_pessoa": "PF", "nome": "João",
                                   "documento": CPF}, USUARIO)
    assert [f["nome"] for f in pessoas.listar("fornecedores", tipo="oficina")] == ["Oficina X"]
    with pytest.raises(RegraNegocioError, match="pessoa física"):
        pessoas.criar("fornecedores", {"tipo": "vendedor_particular", "tipo_pessoa": "PJ", "nome": "Y",
                                       "documento": "45.723.174/0001-10"}, USUARIO)


def test_vendedor_inativar_e_reativar(conn):
    id_ = pessoas.criar("vendedores", {"nome": "Carlos", "cpf": CPF2}, USUARIO)
    # sem movimentação: excluir remove fisicamente
    assert pessoas.excluir("vendedores", id_, USUARIO) == "excluido"
    id_ = pessoas.criar("vendedores", {"nome": "Carlos", "cpf": CPF2}, USUARIO)
    pessoas.reativar("vendedores", id_, USUARIO)  # reativar ativo é inofensivo
    assert pessoas.obter("vendedores", id_)["ativo"] is True


# ---------- marcas / modelos ----------

def test_marca_com_modelo_e_inativada_sem_modelo_e_excluida():
    fiat = marcas_modelos.criar_marca("Fiat", USUARIO)
    vw = marcas_modelos.criar_marca("Volkswagen", USUARIO)
    marcas_modelos.criar_modelo(fiat, "Argo", USUARIO)

    assert marcas_modelos.excluir("marcas", fiat, USUARIO) == "inativado"
    assert marcas_modelos.excluir("marcas", vw, USUARIO) == "excluido"
    assert marcas_modelos.listar_marcas() == []
    assert [m["nome"] for m in marcas_modelos.listar_marcas(incluir_inativos=True)] == ["Fiat"]

    with pytest.raises(RegraNegocioError, match="marca ativa"):
        marcas_modelos.criar_modelo(fiat, "Mobi", USUARIO)
    marcas_modelos.reativar("marcas", fiat, USUARIO)
    marcas_modelos.criar_modelo(fiat, "Mobi", USUARIO)


def test_nomes_unicos_sem_diferenciar_maiusculas():
    fiat = marcas_modelos.criar_marca("Fiat", USUARIO)
    with pytest.raises(RegraNegocioError, match="marca com este nome"):
        marcas_modelos.criar_marca("FIAT", USUARIO)
    marcas_modelos.criar_modelo(fiat, "Argo", USUARIO)
    with pytest.raises(RegraNegocioError, match="modelo com este nome"):
        marcas_modelos.criar_modelo(fiat, "argo", USUARIO)


# ---------- veículos ----------

@pytest.fixture
def modelo_id():
    marca = marcas_modelos.criar_marca("Fiat", USUARIO)
    return marcas_modelos.criar_modelo(marca, "Argo", USUARIO)


def dados_veiculo(modelo_id, **extra):
    return {"modelo_id": modelo_id, "placa": "abc1d23", "chassi": "9BWZZZ377VT004251",
            "ano_fabricacao": 2021, "ano_modelo": 2022, "km": 35000, "cor": "Prata",
            "combustivel": "flex", "cambio": "manual", "preco_venda": "72.900,00", **extra}


def test_veiculo_nasce_cadastrado_com_historico(conn, modelo_id):
    id_ = veiculos.criar(dados_veiculo(modelo_id), USUARIO)
    v = veiculos.obter(id_)
    assert v["status"] == "cadastrado" and v["placa"] == "ABC1D23"
    assert v["preco_venda"] == Decimal("72900.00") and v["marca"] == "Fiat"
    hist = veiculos.historico(id_)
    assert [(h["status_anterior"], h["status_novo"]) for h in hist] == [(None, "cadastrado")]
    assert hist[0]["usuario_email"] == USUARIO


def test_veiculo_validacoes(modelo_id):
    with pytest.raises(RegraNegocioError, match="Placa"):
        veiculos.criar(dados_veiculo(modelo_id, placa="AB12345"), USUARIO)
    with pytest.raises(RegraNegocioError, match="17"):
        veiculos.criar(dados_veiculo(modelo_id, chassi="123"), USUARIO)
    with pytest.raises(RegraNegocioError, match="Preço"):
        veiculos.criar(dados_veiculo(modelo_id, preco_venda="0"), USUARIO)
    with pytest.raises(RegraNegocioError, match="Ano de fabricação"):
        veiculos.criar(dados_veiculo(modelo_id, ano_fabricacao=1900, ano_modelo=1900), USUARIO)


def test_placa_unica_exceto_vendido(conn, modelo_id):
    id_ = veiculos.criar(dados_veiculo(modelo_id), USUARIO)
    with pytest.raises(RegraNegocioError, match="placa"):
        veiculos.criar(dados_veiculo(modelo_id, chassi="9BWZZZ377VT004252"), USUARIO)
    # simula a venda (o fluxo de vendas virá depois): a placa pode voltar a entrar (RN-08)
    conn.execute("UPDATE veiculos SET status = 'vendido' WHERE id = %s", (id_,))
    veiculos.criar(dados_veiculo(modelo_id), USUARIO)


def test_veiculo_excluir_ou_inativar(conn, modelo_id):
    id_ = veiculos.criar(dados_veiculo(modelo_id), USUARIO)
    assert veiculos.excluir(id_, USUARIO) == "excluido"  # ficha sem movimentação

    id_ = veiculos.criar(dados_veiculo(modelo_id), USUARIO)
    conn.execute("UPDATE veiculos SET status = 'em_preparacao' WHERE id = %s", (id_,))
    assert veiculos.excluir(id_, USUARIO) == "inativado"  # já entrou no estoque
    assert veiculos.obter(id_)["ativo"] is False


def test_modelo_com_veiculo_nao_e_excluido(modelo_id):
    veiculos.criar(dados_veiculo(modelo_id), USUARIO)
    assert marcas_modelos.excluir("modelos", modelo_id, USUARIO) == "inativado"


def test_veiculo_vendido_nao_edita(conn, modelo_id):
    id_ = veiculos.criar(dados_veiculo(modelo_id), USUARIO)
    conn.execute("UPDATE veiculos SET status = 'vendido' WHERE id = %s", (id_,))
    with pytest.raises(RegraNegocioError, match="vendido"):
        veiculos.editar(id_, dados_veiculo(modelo_id, cor="Preto"), USUARIO)


# ---------- acessórios ----------

def test_acessorio_crud_e_validacoes(conn):
    id_ = acessorios.criar({"codigo": "tap-01", "nome": "Tapete", "preco_venda": "149,90",
                            "estoque_minimo": 5}, USUARIO)
    linha = conn.execute("SELECT * FROM acessorios WHERE id = %s", (id_,)).fetchone()
    assert linha["codigo"] == "TAP-01" and linha["preco_venda"] == Decimal("149.90")
    with pytest.raises(RegraNegocioError, match="código"):
        acessorios.criar({"codigo": "TAP-01", "nome": "Outro", "preco_venda": "10"}, USUARIO)
    with pytest.raises(RegraNegocioError, match="negativo"):
        acessorios.criar({"codigo": "X", "nome": "X", "preco_venda": "10", "estoque_minimo": -1}, USUARIO)
    assert acessorios.excluir(id_, USUARIO) == "excluido"


# ---------- usuários / acesso ----------

def test_primeiro_admin_vem_dos_secrets_e_desconhecido_e_barrado(conn):
    admin = usuarios.autorizar("Chefe@Loja.com", "Chefe", admins={"chefe@loja.com"})
    assert admin["perfil"] == "admin" and admin["email"] == "chefe@loja.com"
    assert usuarios.autorizar("chefe@loja.com", "Chefe", admins=set())["id"] == admin["id"]
    assert usuarios.autorizar("intruso@gmail.com", "X", admins={"chefe@loja.com"}) is None

    conn.execute("UPDATE usuarios SET ativo = false")
    assert usuarios.autorizar("chefe@loja.com", "Chefe", admins={"chefe@loja.com"}) is None
