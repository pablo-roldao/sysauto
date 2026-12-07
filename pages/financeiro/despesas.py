"""Despesas gerais (RN-27): cada despesa gera as contas a pagar; "já paga" baixa na hora.
Cancelar estorna os títulos (bloqueado se algum já tiver baixa)."""

from datetime import date

import pandas as pd
import streamlit as st

from core.auth import usuario_atual
from pages._ui import executar, formatar_data, formatar_moeda, mostrar_aviso, selecionar_opcao, tabela_simples
from services import despesas as svc
from services import financeiro
from services.permissoes import pode_editar

sessao = usuario_atual()
usuario = sessao.email
edita = pode_editar(sessao.perfil, "despesas")


def limpar(prefixo: str) -> None:
    for chave in [k for k in st.session_state if str(k).startswith(prefixo)]:
        del st.session_state[chave]


@st.dialog("Nova despesa", width="large")
def dialogo_nova() -> None:
    opcoes = svc.opcoes()
    fornecedores = {f["id"]: f["nome"] for f in opcoes["fornecedores"]}
    contas = {c["id"]: f"{c['nome']} ({formatar_moeda(c['saldo'])})" for c in opcoes["contas"]}
    c1, c2 = st.columns([1, 2])
    with c1:
        categoria = selecionar_opcao("Categoria *", svc.CATEGORIAS, None, "dpf_categoria")
    descricao = c2.text_input("Descrição *", placeholder="Aluguel de dezembro, conta de energia...",
                              key="dpf_descricao")
    c3, c4 = st.columns(2)
    fornecedor = c3.selectbox("Fornecedor", list(fornecedores), format_func=fornecedores.get, index=None,
                              placeholder="Opcional", key="dpf_fornecedor")
    favorecido = c4.text_input("Favorecido", placeholder="Sem fornecedor cadastrado: quem recebe",
                               key="dpf_favorecido")
    c5, c6, c7 = st.columns(3)
    valor = c5.number_input("Valor total (R$) *", min_value=0.0, step=100.0, format="%.2f", key="dpf_valor")
    competencia = c6.date_input("Competência *", value=date.today(), max_value=date.today(), format="DD/MM/YYYY",
                                key="dpf_data", help="Data da despesa para o fluxo e o BI.")
    ja_paga = c7.toggle("Já paga", key="dpf_ja_paga", help="Cria o título e registra o pagamento na hora.")
    if ja_paga:
        conta = st.selectbox("Paga com a conta *", list(contas), format_func=contas.get, index=None,
                             placeholder="Selecione", key="dpf_conta")
        parcelas, vencimento = 1, competencia
    else:
        conta = None
        c8, c9 = st.columns(2)
        parcelas = c8.number_input("Parcelas", min_value=1, max_value=60, value=1, step=1, key="dpf_parcelas")
        vencimento = c9.date_input("1º vencimento", value=date.today(), format="DD/MM/YYYY", key="dpf_vencimento")
    if st.button("Lançar despesa", type="primary", icon=":material/check:", key="dpf_salvar"):
        dados = {"categoria": categoria, "descricao": descricao, "fornecedor_id": fornecedor,
                 "favorecido": favorecido, "valor": valor, "parcelas": parcelas, "primeiro_vencimento": vencimento,
                 "data_operacao": competencia, "ja_paga": ja_paga, "conta_financeira_id": conta}
        if executar(lambda: svc.criar(dados, usuario), "Despesa lançada."):
            st.rerun()


@st.dialog("Cancelar despesa")
def dialogo_cancelar(despesa: dict) -> None:
    st.write(f"Cancelar **{despesa['descricao']}** ({formatar_moeda(despesa['valor'])})? Os títulos em aberto são "
             "estornados. Se algum já foi pago, estorne a baixa em Contas a pagar antes.")
    motivo = st.text_input("Motivo *", key="dc_motivo")
    if st.button("Cancelar despesa", type="primary", icon=":material/undo:", key="dc_conf"):
        if executar(lambda: svc.cancelar(despesa["id"], motivo, usuario), "Despesa cancelada."):
            st.rerun()


mostrar_aviso()
st.title("Despesas")
with st.container(horizontal=True, vertical_alignment="bottom"):
    busca = st.text_input("Buscar", key="dp_busca", placeholder="Descrição ou favorecido")
    categoria = selecionar_opcao("Categoria", {"": "Todas", **svc.CATEGORIAS},
                                 st.session_state.get("dp_filtro_categoria"), "dp_filtro_categoria")
    situacao = selecionar_opcao("Situação", {"": "Todas", **svc.SITUACOES},
                                st.session_state.get("dp_filtro_situacao"), "dp_filtro_situacao")
    if edita and st.button("Nova despesa", icon=":material/add:", type="primary", key="dp_nova"):
        limpar("dpf_")
        dialogo_nova()

lista = svc.listar(busca, categoria or None, situacao or None)
ativas = [d for d in lista if d["situacao"] != "cancelada"]
c1, c2 = st.columns(2)
c1.metric("Total lançado", formatar_moeda(sum(d["valor"] for d in ativas)), border=True)
c2.metric("Em aberto", formatar_moeda(sum(d["valor"] - d["valor_pago"] for d in ativas)), border=True)

if not lista:
    st.info("Nenhuma despesa lançada.", icon=":material/info:")
else:
    evento = st.dataframe(pd.DataFrame([{
        "Competência": formatar_data(d["data_operacao"]), "Categoria": svc.CATEGORIAS[d["categoria"]],
        "Descrição": d["descricao"], "Favorecido": d["favorecido"], "Valor": formatar_moeda(d["valor"]),
        "Parcelas": d["parcelas"], "Pago": formatar_moeda(d["valor_pago"]), "Situação": svc.SITUACOES[d["situacao"]],
    } for d in lista]), hide_index=True, on_select="rerun", selection_mode="single-row", key="dp_tabela",
        alt="Despesas gerais com categoria, valor, pago e situação")
    st.caption("Selecione uma despesa para ver os títulos. O pagamento é feito em Contas a pagar.")
    if evento.selection.rows and evento.selection.rows[0] < len(lista):
        despesa = lista[evento.selection.rows[0]]
        with st.container(border=True):
            st.subheader(despesa["descricao"])
            if edita and st.button("Cancelar despesa", icon=":material/undo:", key="dp_cancelar",
                                   disabled=despesa["situacao"] == "cancelada"):
                limpar("dc_")
                dialogo_cancelar(despesa)
            if despesa["situacao"] == "cancelada":
                st.caption(f"Cancelada por {despesa['estornada_por']}: {despesa['motivo_estorno']}")
            tabela_simples([{"Vencimento": formatar_data(t["vencimento"]), "Descrição": t["descricao"],
                             "Valor": formatar_moeda(t["valor"]), "Pago": formatar_moeda(t["valor_pago"]),
                             "Status": financeiro.STATUS_TITULO[t["status"]]}
                            for t in svc.detalhe(despesa["id"])["titulos"]], "Contas a pagar da despesa")
