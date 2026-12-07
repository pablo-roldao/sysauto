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
    "pages/em_construcao.py",
    "pages/admin/usuarios.py",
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
