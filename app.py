"""Ponto de entrada do SysAuto: exige login e monta a navegação por módulo."""

import streamlit as st

from core.auth import (
    acesso_negado,
    exigir_login_google,
    guardar_usuario,
    tela_configuracao_pendente,
)
from core.config import pendencias_configuracao
from pages._rotas import ROTAS, SECOES
from services import permissoes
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


# Só as páginas do perfil entram no st.navigation: as demais nem têm rota (RN-30).
visiveis = permissoes.paginas_visiveis(sessao.perfil)
paginas = {}
for secao, chaves in SECOES.items():
    permitidas = [st.Page(ROTAS[c][0], title=ROTAS[c][1], icon=ROTAS[c][2], default=c == "inicio")
                  for c in chaves if c in visiveis]
    if permitidas:
        paginas[secao] = permitidas

with st.sidebar:
    st.markdown(f"**{sessao.nome}**  \n{sessao.email}  \nPerfil: {usuarios_service.PERFIS[sessao.perfil]}")
    st.button("Sair", on_click=st.logout, icon=":material/logout:")

st.navigation(paginas).run()
