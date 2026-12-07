"""Ponto de entrada do SysAuto: exige login e monta a navegação por módulo."""

import streamlit as st

from core.auth import (
    acesso_negado,
    exigir_login_google,
    guardar_usuario,
    tela_configuracao_pendente,
)
from core.config import pendencias_configuracao
from services import usuarios as usuarios_service

st.set_page_config(page_title="SysAuto", page_icon=":material/directions_car:", layout="wide")

pendencias = pendencias_configuracao()
if pendencias:
    tela_configuracao_pendente(pendencias)

email, nome = exigir_login_google()

try:
    usuario = usuarios_service.autorizar(email, nome)
except Exception as erro:  # banco fora do ar ou mal configurado
    st.error(f"Não foi possível conectar ao banco de dados: {type(erro).__name__}. Verifique [database] url.")
    st.stop()

if usuario is None:
    acesso_negado(email)

sessao = guardar_usuario(usuario)


def em_construcao(titulo: str, icone: str, url: str) -> st.Page:
    return st.Page("pages/em_construcao.py", title=titulo, icon=icone, url_path=url)


paginas = {
    "": [st.Page("pages/inicio.py", title="Início", icon=":material/home:", default=True)],
    "Cadastros": [
        st.Page("pages/cadastros/clientes.py", title="Clientes", icon=":material/person:"),
        st.Page("pages/cadastros/fornecedores.py", title="Fornecedores", icon=":material/handshake:"),
        st.Page("pages/cadastros/vendedores.py", title="Vendedores", icon=":material/badge:"),
        st.Page("pages/cadastros/marcas_modelos.py", title="Marcas e modelos", icon=":material/sell:"),
    ],
    "Compras": [em_construcao("Compras de veículos", ":material/shopping_cart:", "compras")],
    "Estoque": [
        st.Page("pages/estoque/veiculos.py", title="Veículos", icon=":material/directions_car:"),
        st.Page("pages/estoque/acessorios.py", title="Acessórios e peças", icon=":material/build:"),
    ],
    "Preparação": [em_construcao("Serviços de preparação", ":material/car_repair:", "preparacao")],
    "Vendas": [em_construcao("Vendas", ":material/point_of_sale:", "vendas")],
    "Financeiro": [em_construcao("Financeiro", ":material/account_balance:", "financeiro")],
}

with st.sidebar:
    st.markdown(f"**{sessao.nome}**  \n{sessao.email}  \nPerfil: {usuarios_service.PERFIS[sessao.perfil]}")
    st.button("Sair", on_click=st.logout, icon=":material/logout:")

st.navigation(paginas).run()
