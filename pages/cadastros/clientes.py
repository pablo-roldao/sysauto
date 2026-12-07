import streamlit as st

from core.auth import usuario_atual
from pages._ui import Crud, campos_contato, formatar_documento, selecionar_opcao
from services import pessoas

usuario = usuario_atual().email
TABELA = "clientes"


def formulario(r: dict | None) -> dict:
    r = r or {}
    c1, c2 = st.columns([1, 3])
    with c1:
        tipo = selecionar_opcao("Tipo", {"PF": "Pessoa física", "PJ": "Pessoa jurídica"}, r.get("tipo_pessoa"), "cli_tipo")
    nome = c2.text_input("Nome / razão social *", r.get("nome") or "", key="cli_nome")
    documento = st.text_input("CPF *" if tipo == "PF" else "CNPJ *", formatar_documento(r.get("documento")),
                              key="cli_doc", help="Com ou sem pontuação")
    return {"tipo_pessoa": tipo, "nome": nome, "documento": documento, **campos_contato(r, "cli")}


Crud(
    chave="clientes",
    titulo="Clientes",
    nome_singular="cliente",
    colunas={"nome": "Nome", "tipo_pessoa": "Tipo", "documento": "CPF/CNPJ", "telefone": "Telefone",
             "email": "E-mail", "cidade": "Cidade", "uf": "UF"},
    formatadores={"documento": formatar_documento},
    carregar=lambda busca, inativos: pessoas.listar(TABELA, busca, inativos),
    formulario=formulario,
    criar=lambda dados: pessoas.criar(TABELA, dados, usuario),
    editar=lambda id_, dados: pessoas.editar(TABELA, id_, dados, usuario),
    excluir=lambda id_: pessoas.excluir(TABELA, id_, usuario),
    reativar=lambda id_: pessoas.reativar(TABELA, id_, usuario),
).render()
