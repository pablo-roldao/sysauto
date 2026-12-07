"""Contas a receber geradas pelas vendas (cartão, financiamento + retorno, parcelado próprio).
Só consulta: nenhum título é criado à mão. As baixas entram no módulo Financeiro (RN-26)."""

import pandas as pd
import streamlit as st

from pages._ui import formatar_data, formatar_moeda, selecionar_opcao
from services import financeiro as svc

st.title("Contas a receber")
with st.container(horizontal=True, vertical_alignment="bottom"):
    busca = st.text_input("Buscar", key="cr_busca", placeholder="Devedor ou descrição")
    status = selecionar_opcao("Status", {"": "Todos", **svc.STATUS_TITULO}, st.session_state.get("cr_status"),
                              "cr_status")
    origem = selecionar_opcao("Origem", {"": "Todas", **svc.ORIGENS_RECEBER}, st.session_state.get("cr_origem"),
                              "cr_origem")

titulos = svc.listar_contas_receber(busca, status or None, origem or None)
abertos = [t for t in titulos if t["status"] in ("aberta", "vencida")]
vencidos = [t for t in titulos if t["status"] == "vencida"]
c1, c2, c3 = st.columns(3)
c1.metric("A receber", formatar_moeda(sum(t["saldo"] for t in abertos)), border=True)
c2.metric("Vencido", formatar_moeda(sum(t["saldo"] for t in vencidos)), border=True)
c3.metric("Títulos listados", len(titulos), border=True)

if not titulos:
    st.info("Nenhuma conta a receber. Elas são geradas ao aprovar vendas a prazo.", icon=":material/info:")
else:
    tabela = pd.DataFrame([{
        "Vencimento": formatar_data(t["vencimento"]),
        "Devedor": t["devedor"],
        "Descrição": t["descricao"],
        "Origem": svc.ORIGENS_RECEBER[t["origem"]],
        "Valor": formatar_moeda(t["valor"]),
        "Saldo": formatar_moeda(t["saldo"]),
        "Status": svc.STATUS_TITULO[t["status"]],
    } for t in titulos])
    destaque = tabela.style.apply(
        lambda linha: ["color: #b42318; font-weight: 600" if linha["Status"] == "Vencida" else ""] * len(linha),
        axis=1)
    st.dataframe(destaque, hide_index=True, alt="Contas a receber com vencimento, devedor, valor e status")
    st.caption("Vencidas aparecem em vermelho. Baixas (recebimentos) entram no módulo Financeiro.")
