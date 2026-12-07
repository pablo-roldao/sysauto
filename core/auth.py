"""Login com Google via st.login() nativo e acesso ao usuário da sessão."""

from __future__ import annotations

from dataclasses import dataclass

import streamlit as st


@dataclass(frozen=True)
class Usuario:
    email: str
    nome: str
    perfil: str


CHAVE_SESSAO = "usuario_autorizado"


def tela_configuracao_pendente(pendencias: list[str]) -> None:
    st.title("SysAuto")
    st.warning("Configuração pendente: o app ainda não tem os segredos necessários.")
    st.markdown("Preencha `.streamlit/secrets.toml` (modelo em `.streamlit/secrets.toml.example`):")
    for item in pendencias:
        st.markdown(f"- `{item}`")
    st.markdown("Passo a passo completo: `docs/setup.md`.")
    st.stop()


def exigir_login_google() -> tuple[str, str]:
    """Para a execução até o usuário entrar com Google. Devolve (email, nome)."""
    if not st.user.is_logged_in:
        st.title("SysAuto")
        st.caption("ERP da corretora de veículos seminovos")
        st.button("Entrar com Google", on_click=st.login, type="primary")
        st.stop()
    email = (st.user.get("email") or "").lower()
    nome = st.user.get("name") or email
    return email, nome


def guardar_usuario(usuario: dict) -> Usuario:
    sessao = Usuario(email=usuario["email"], nome=usuario["nome"], perfil=usuario["perfil"])
    st.session_state[CHAVE_SESSAO] = sessao
    return sessao


def usuario_atual() -> Usuario:
    """Usuário autorizado da sessão. Use o .email para gravar usuario_email."""
    usuario = st.session_state.get(CHAVE_SESSAO)
    if usuario is None:
        st.error("Sessão sem usuário autenticado.")
        st.stop()
    return usuario


def acesso_negado(email: str) -> None:
    st.title("SysAuto")
    st.error(f"O e-mail {email} não tem acesso ao sistema. Peça a um administrador para cadastrá-lo.")
    st.button("Sair", on_click=st.logout)
    st.stop()
