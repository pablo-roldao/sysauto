import streamlit as st

from core.auth import usuario_atual
from pages._ui import Crud, campos_contato, formatar_documento, selecionar_opcao
from services import pessoas

usuario = usuario_atual().email
TABELA = "fornecedores"
FILTRO_TODOS = {"": "Todos os tipos", **pessoas.TIPOS_FORNECEDOR}


def filtro_tipo() -> None:
    selecionar_opcao("Tipo de fornecedor", FILTRO_TODOS, st.session_state.get("forn_filtro"), "forn_filtro")


def formulario(r: dict | None) -> dict:
    r = r or {}
    c1, c2 = st.columns(2)
    with c1:
        categoria = selecionar_opcao("Tipo de fornecedor *", pessoas.TIPOS_FORNECEDOR, r.get("tipo"), "forn_tipo")
    with c2:
        tipo = selecionar_opcao("Pessoa", {"PF": "Pessoa física", "PJ": "Pessoa jurídica"},
                                r.get("tipo_pessoa") or ("PF" if categoria == "vendedor_particular" else "PJ"),
                                "forn_pessoa")
    nome = st.text_input("Nome / razão social *", r.get("nome") or "", key="forn_nome")
    c3, c4 = st.columns(2)
    documento = c3.text_input("CPF *" if tipo == "PF" else "CNPJ *", formatar_documento(r.get("documento")),
                              key="forn_doc", help="Com ou sem pontuação")
    chave_pix = c4.text_input("Chave PIX", r.get("chave_pix") or "", key="forn_pix")
    return {"tipo": categoria, "tipo_pessoa": tipo, "nome": nome, "documento": documento,
            "chave_pix": chave_pix, **campos_contato(r, "forn")}


Crud(
    chave="fornecedores",
    titulo="Fornecedores",
    nome_singular="fornecedor",
    colunas={"nome": "Nome", "tipo": "Tipo", "documento": "CPF/CNPJ", "telefone": "Telefone",
             "email": "E-mail", "cidade": "Cidade", "uf": "UF"},
    formatadores={"documento": formatar_documento, "tipo": pessoas.TIPOS_FORNECEDOR.get},
    filtros_extras=filtro_tipo,
    carregar=lambda busca, inativos: pessoas.listar(TABELA, busca, inativos,
                                                    tipo=st.session_state.get("forn_filtro") or None),
    formulario=formulario,
    criar=lambda dados: pessoas.criar(TABELA, dados, usuario),
    editar=lambda id_, dados: pessoas.editar(TABELA, id_, dados, usuario),
    excluir=lambda id_: pessoas.excluir(TABELA, id_, usuario),
    reativar=lambda id_: pessoas.reativar(TABELA, id_, usuario),
).render()
