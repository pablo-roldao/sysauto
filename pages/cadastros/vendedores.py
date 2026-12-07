import streamlit as st

from core.auth import usuario_atual
from pages._ui import Crud, formatar_documento
from services import pessoas

usuario = usuario_atual().email
TABELA = "vendedores"


def formulario(r: dict | None) -> dict:
    r = r or {}
    nome = st.text_input("Nome *", r.get("nome") or "", key="vend_nome")
    cpf = st.text_input("CPF *", formatar_documento(r.get("cpf")), key="vend_cpf")
    c1, c2 = st.columns(2)
    telefone = c1.text_input("Telefone", r.get("telefone") or "", key="vend_tel")
    email = c2.text_input("E-mail", r.get("email") or "", key="vend_email")
    return {"nome": nome, "cpf": cpf, "telefone": telefone, "email": email}


Crud(
    chave="vendedores",
    titulo="Vendedores",
    nome_singular="vendedor",
    colunas={"nome": "Nome", "cpf": "CPF", "telefone": "Telefone", "email": "E-mail"},
    formatadores={"cpf": formatar_documento},
    carregar=lambda busca, inativos: pessoas.listar(TABELA, busca, inativos),
    formulario=formulario,
    criar=lambda dados: pessoas.criar(TABELA, dados, usuario),
    editar=lambda id_, dados: pessoas.editar(TABELA, id_, dados, usuario),
    excluir=lambda id_: pessoas.excluir(TABELA, id_, usuario),
    reativar=lambda id_: pessoas.reativar(TABELA, id_, usuario),
).render()
