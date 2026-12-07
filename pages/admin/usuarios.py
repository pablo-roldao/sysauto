"""Usuários autorizados a entrar no sistema (RN-29, RN-30). Só perfil admin."""

import streamlit as st

from core.auth import usuario_atual
from pages._ui import Crud, selecionar_opcao
from services import usuarios as svc

usuario = usuario_atual().email


def formulario(r: dict | None) -> dict:
    r = r or {}
    email = st.text_input("E-mail Google *", r.get("email") or "", key="usu_email",
                          placeholder="nome@gmail.com")
    nome = st.text_input("Nome *", r.get("nome") or "", key="usu_nome")
    perfil = selecionar_opcao("Perfil *", svc.PERFIS, r.get("perfil"), "usu_perfil")
    st.caption("O usuário entra com a conta Google deste e-mail. Para quem não está na lista de "
               "usuários de teste do OAuth Client, o Google também precisa liberar o acesso.")
    return {"email": email, "nome": nome, "perfil": perfil}


Crud(
    chave="usuarios",
    titulo="Usuários",
    nome_singular="usuário",
    colunas={"nome": "Nome", "email": "E-mail", "perfil": "Perfil"},
    formatadores={"perfil": svc.PERFIS.get},
    descrever=lambda r: f"{r['nome']} ({r['email']})",
    carregar=lambda busca, inativos: svc.listar(busca, inativos),
    formulario=formulario,
    criar=lambda d: svc.criar(d, usuario),
    editar=lambda id_, d: svc.editar(id_, d, usuario),
    excluir=lambda id_: svc.inativar(id_, usuario),
    reativar=lambda id_: svc.reativar(id_, usuario),
    rotulo_excluir="Inativar",
).render()
