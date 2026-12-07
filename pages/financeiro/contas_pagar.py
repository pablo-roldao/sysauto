"""Contas a pagar geradas pelas operações (compras, débitos de veículos). Só consulta:
nenhum título de compra é criado à mão. As baixas entram no módulo Financeiro (RN-26)."""

import pandas as pd
import streamlit as st

from pages._ui import formatar_data, formatar_moeda, selecionar_opcao
from services import financeiro as svc

st.title("Contas a pagar")
with st.container(horizontal=True, vertical_alignment="bottom"):
    busca = st.text_input("Buscar", key="cp_busca", placeholder="Favorecido ou descrição")
    status = selecionar_opcao("Status", {"": "Todos", **svc.STATUS_TITULO}, st.session_state.get("cp_status"),
                              "cp_status")
    origem = selecionar_opcao("Origem", {"": "Todas", **svc.ORIGENS_PAGAR}, st.session_state.get("cp_origem"),
                              "cp_origem")

titulos = svc.listar_contas_pagar(busca, status or None, origem or None)
abertos = [t for t in titulos if t["status"] in ("aberta", "vencida")]
vencidos = [t for t in titulos if t["status"] == "vencida"]
c1, c2, c3 = st.columns(3)
c1.metric("Em aberto", formatar_moeda(sum(t["saldo"] for t in abertos)), border=True)
c2.metric("Vencido", formatar_moeda(sum(t["saldo"] for t in vencidos)), border=True)
c3.metric("Títulos listados", len(titulos), border=True)

if not titulos:
    st.info("Nenhuma conta a pagar. Elas são geradas ao aprovar compras.", icon=":material/info:")
else:
    tabela = pd.DataFrame([{
        "Vencimento": formatar_data(t["vencimento"]),
        "Favorecido": t["favorecido"],
        "Descrição": t["descricao"],
        "Origem": svc.ORIGENS_PAGAR[t["origem"]],
        "Valor": formatar_moeda(t["valor"]),
        "Saldo": formatar_moeda(t["saldo"]),
        "Status": svc.STATUS_TITULO[t["status"]],
    } for t in titulos])
    destaque = tabela.style.apply(
        lambda linha: ["color: #b42318; font-weight: 600" if linha["Status"] == "Vencida" else ""] * len(linha),
        axis=1)
    st.dataframe(destaque, hide_index=True, alt="Contas a pagar com vencimento, favorecido, valor e status")
    st.caption("Vencidas aparecem em vermelho. Baixas (pagamentos) entram no módulo Financeiro.")
