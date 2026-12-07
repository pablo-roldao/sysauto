"""Fluxo de caixa (RN-28): realizado (movimentações) e previsto (títulos em aberto), por dia
ou mês, com saldo acumulado. Só interface: o cálculo está em services/fluxo_caixa.py."""

from datetime import date, timedelta

import pandas as pd
import streamlit as st

from pages._ui import formatar_data, formatar_moeda
from services import financeiro
from services import fluxo_caixa as svc
from services.erros import RegraNegocioError

st.title("Fluxo de caixa")
with st.container(horizontal=True, vertical_alignment="bottom"):
    visao = st.segmented_control("Visão", ["realizado", "previsto"], default="realizado", key="fc_visao",
                                 format_func={"realizado": "Realizado", "previsto": "Previsto"}.get)
    agrupamento = st.segmented_control("Agrupar por", list(svc.AGRUPAMENTOS), default="dia", key="fc_agrupamento",
                                       format_func=svc.AGRUPAMENTOS.get)
    hoje = date.today()
    if visao == "previsto":
        ate = st.date_input("Até", value=hoje + timedelta(days=90), min_value=hoje, format="DD/MM/YYYY",
                            key="fc_ate")
    else:
        inicio = st.date_input("De", value=hoje - timedelta(days=30), max_value=hoje, format="DD/MM/YYYY",
                               key="fc_de")
        fim = st.date_input("Até", value=hoje, max_value=hoje, format="DD/MM/YYYY", key="fc_fim")
        contas = {c["id"]: c["nome"] for c in financeiro.listar_contas()}
        conta = st.selectbox("Conta", list(contas), format_func=contas.get, index=None, placeholder="Todas",
                             key="fc_conta")

try:
    if visao == "previsto":
        dados = svc.previsto(ate, agrupamento or "dia")
    else:
        dados = svc.realizado(inicio, fim, agrupamento or "dia", conta)
except RegraNegocioError as erro:
    st.error(str(erro))
    st.stop()

c1, c2, c3, c4 = st.columns(4)
c1.metric("Saldo inicial" if visao != "previsto" else "Saldo hoje", formatar_moeda(dados["saldo_inicial"]),
          border=True)
c2.metric("Entradas" if visao != "previsto" else "A receber", formatar_moeda(dados["entradas"]), border=True)
c3.metric("Saídas" if visao != "previsto" else "A pagar", formatar_moeda(dados["saidas"]), border=True)
c4.metric("Saldo final" if visao != "previsto" else "Saldo projetado", formatar_moeda(dados["saldo_final"]),
          border=True)
if visao == "previsto":
    st.caption("Começa no saldo atual de todas as contas e soma os títulos em aberto pelo vencimento. "
               f"Títulos já vencidos entram na data de hoje (líquido de {formatar_moeda(dados['vencidos'])}).")
else:
    st.caption("Movimentações efetivas (compras e vendas à vista, baixas, aportes, estornos). "
               "Transferências se anulam quando nenhuma conta é escolhida.")

linhas = dados["linhas"]
if not linhas:
    st.info("Nenhum lançamento no período.", icon=":material/info:")
    st.stop()

formato = "%m/%Y" if agrupamento == "mes" else "%d/%m/%Y"
grafico = pd.DataFrame({
    "Período": [l["periodo"].strftime(formato) for l in linhas],
    "Entradas": [float(l["entradas"]) for l in linhas],
    "Saídas": [float(l["saidas"]) for l in linhas],
    "Saldo acumulado": [float(l["saldo"]) for l in linhas],
})
st.echarts_chart(
    {
        "legend": {},
        "tooltip": {"trigger": "axis", "valueFormatter": "dollar"},
        "dataset": {"source": grafico},
        "xAxis": {"type": "category"},
        "yAxis": {"axisLabel": {"formatter": "compact"}},
        "series": [
            {"type": "bar", "name": "Entradas", "encode": {"x": "Período", "y": "Entradas"}},
            {"type": "bar", "name": "Saídas", "encode": {"x": "Período", "y": "Saídas"}},
            {"type": "line", "name": "Saldo acumulado", "encode": {"x": "Período", "y": "Saldo acumulado"}},
        ],
    },
    alt=f"Fluxo de caixa {visao}: entradas e saídas por período, saldo final de "
        f"{formatar_moeda(dados['saldo_final'])}",
)
st.dataframe(pd.DataFrame([{
    "Período": l["periodo"].strftime(formato) if agrupamento == "mes" else formatar_data(l["periodo"]),
    "Entradas": formatar_moeda(l["entradas"]), "Saídas": formatar_moeda(l["saidas"]),
    "Líquido": formatar_moeda(l["liquido"]), "Saldo acumulado": formatar_moeda(l["saldo"]),
} for l in linhas]), hide_index=True, alt="Fluxo de caixa por período com saldo acumulado")
