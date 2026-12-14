"""Tela inicial: o que está pendente em cada módulo (conforme o perfil), com atalho para a
tela que resolve, e o roteiro de primeiros passos enquanto o ciclo ainda não foi feito."""

from decimal import Decimal

import streamlit as st

from core.auth import usuario_atual
from pages._rotas import ROTAS
from pages._ui import atalho, formatar_moeda, mostrar_aviso
from services import painel
from services.permissoes import paginas_visiveis

sessao = usuario_atual()
visiveis = paginas_visiveis(sessao.perfil)

mostrar_aviso()
st.title("SysAuto")
st.caption(f"Olá, {sessao.nome.split()[0]}. Aqui está o que pede atenção hoje.")

passos = [p for p in painel.primeiros_passos() if p["pagina"] in visiveis]
if passos and not all(p["feito"] for p in passos[:-1]):
    with st.container(border=True):
        st.subheader("Primeiros passos")
        st.caption("O ciclo da loja, do caixa à venda. Cada passo leva à tela certa; os já feitos ficam marcados.")
        for n, passo in enumerate(passos, start=1):
            with st.container(horizontal=True, vertical_alignment="center"):
                if passo["feito"]:
                    st.badge(f"{n}. Feito", icon=":material/check:", color="green")
                else:
                    st.badge(f"{n}. A fazer", color="gray")
                st.markdown(passo["texto"], width="stretch")
                atalho(passo["pagina"], f"Abrir {ROTAS[passo['pagina']][1]}")

pendencias = painel.pendencias(sessao.perfil)
st.subheader("Pendências")
if not pendencias:
    st.success("Nada pendente nas telas do seu perfil.", icon=":material/task_alt:")
else:
    colunas = st.columns(3)
    for n, item in enumerate(pendencias):
        with colunas[n % 3].container(border=True, height="stretch"):
            st.metric(ROTAS[item["pagina"]][1], item["quantidade"])
            st.write(item["texto"])
            extra = item["extra"]
            if isinstance(extra, Decimal):
                st.caption(f"{formatar_moeda(extra)} vencidos")
            elif extra:
                st.caption(f"{extra} vence(m) em até 3 dias")
            atalho(item["pagina"])
