import streamlit as st

from core.auth import usuario_atual
from pages._ui import Crud, formatar_moeda
from services import acessorios as svc
from services.permissoes import pode_editar

usuario = usuario_atual().email
somente_leitura = not pode_editar(usuario_atual().perfil, "acessorios")


def formulario(r: dict | None) -> dict:
    r = r or {}
    c1, c2 = st.columns([1, 3])
    codigo = c1.text_input("Código *", r.get("codigo") or "", key="ac_codigo")
    nome = c2.text_input("Nome *", r.get("nome") or "", key="ac_nome")
    descricao = st.text_area("Descrição", r.get("descricao") or "", key="ac_desc")
    c3, c4 = st.columns(2)
    preco = c3.text_input("Preço de venda (R$) *", f"{r['preco_venda']:.2f}".replace(".", ",") if r else "",
                          key="ac_preco", placeholder="0,00")
    minimo = c4.number_input("Estoque mínimo *", value=int(r.get("estoque_minimo") or 0), step=1, key="ac_minimo")
    st.caption("A quantidade em estoque é calculada pelas movimentações (entradas por compra, saídas por venda ou preparação).")
    return {"codigo": codigo, "nome": nome, "descricao": descricao, "preco_venda": preco, "estoque_minimo": minimo}


Crud(
    chave="acessorios",
    titulo="Acessórios e peças",
    nome_singular="acessório",
    colunas={"codigo": "Código", "nome": "Nome", "preco_venda": "Preço de venda", "estoque_minimo": "Estoque mínimo"},
    formatadores={"preco_venda": formatar_moeda},
    carregar=lambda busca, inativos: svc.listar(busca, inativos),
    formulario=formulario,
    criar=lambda d: svc.criar(d, usuario),
    editar=lambda id_, d: svc.editar(id_, d, usuario),
    excluir=lambda id_: svc.excluir(id_, usuario),
    reativar=lambda id_: svc.reativar(id_, usuario),
    somente_leitura=somente_leitura,
).render()
