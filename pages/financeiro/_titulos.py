"""Tela comum de Contas a pagar e Contas a receber: filtros (começa nos títulos em aberto),
vencidos em destaque, "Pagar"/"Receber" na linha com baixa total ou parcial, e estorno na
linha da baixa (RN-26, RN-28). Os títulos nascem só nas operações."""

from __future__ import annotations

from datetime import date

import streamlit as st

from core.auth import usuario_atual
from pages._ui import executar, formatar_data, formatar_moeda, mostrar_aviso, selecionar_opcao, tabela_com_acoes
from services import financeiro as svc
from services.permissoes import pode_editar

TEXTOS = {
    "pagar": {"titulo": "Contas a pagar", "p": "cp", "pessoa": "favorecido", "Pessoa": "Favorecido",
              "origens": svc.ORIGENS_PAGAR, "aberto": "Em aberto", "baixado": "Pago no período",
              "acao": "Pagar", "verbo": "Pagamento", "vazio": "Elas nascem ao aprovar compras, concluir "
              "serviços de prestador, lançar despesas e devolver valores de vendas."},
    "receber": {"titulo": "Contas a receber", "p": "cr", "pessoa": "devedor", "Pessoa": "Devedor",
                "origens": svc.ORIGENS_RECEBER, "aberto": "A receber", "baixado": "Recebido no período",
                "acao": "Receber", "verbo": "Recebimento", "vazio": "Elas nascem ao aprovar vendas no cartão, "
                "financiadas ou parceladas."},
}


def _baixar(tipo: str, titulo_id: int, valor, conta, usuario: str, dia: date):
    funcao = svc.baixar_conta_pagar if tipo == "pagar" else svc.baixar_conta_receber
    return funcao(titulo_id, valor, conta, usuario, dia)


def tela(tipo: str) -> None:
    t = TEXTOS[tipo]
    p = t["p"]
    sessao = usuario_atual()
    usuario = sessao.email
    edita = pode_editar(sessao.perfil, f"contas_{tipo}")

    @st.dialog(f"{t['verbo']} do título")
    def dialogo_baixa(titulo: dict) -> None:
        contas = {c["id"]: f"{c['nome']} ({formatar_moeda(c['saldo'])})" for c in svc.listar_contas()}
        st.write(f"**{titulo[t['pessoa']]}**: {titulo['descricao']}. Saldo do título: "
                 f"**{formatar_moeda(titulo['saldo'])}**. Pode ser parcial; sem juros nem multa.")
        c1, c2 = st.columns(2)
        valor = c1.number_input("Valor (R$) *", min_value=0.01, max_value=float(titulo["saldo"]),
                                value=float(titulo["saldo"]), step=100.0, format="%.2f", key=f"{p}b_valor")
        conta = c2.selectbox("Conta financeira *", list(contas), format_func=contas.get,
                             index=0 if len(contas) == 1 else None, placeholder="Selecione", key=f"{p}b_conta")
        dia = st.date_input("Data", value=date.today(), min_value=titulo["data_operacao"], max_value=date.today(),
                            format="DD/MM/YYYY", key=f"{p}b_data")
        if st.button(t["acao"], type="primary", icon=":material/check:", key=f"{p}b_salvar"):
            if executar(lambda: _baixar(tipo, titulo["id"], valor, conta, usuario, dia), f"{t['verbo']} registrado."):
                st.rerun()

    @st.dialog("Estornar baixa")
    def dialogo_estorno(baixa: dict) -> None:
        st.write(f"Estornar a baixa de **{formatar_moeda(baixa['valor'])}** em {formatar_data(baixa['data_operacao'])}"
                 f" ({baixa['conta']})? O valor volta ao título e a movimentação da conta é estornada.")
        motivo = st.text_input("Motivo *", key=f"{p}e_motivo")
        dia = st.date_input("Data do estorno", value=date.today(), min_value=baixa["data_operacao"],
                            max_value=date.today(), format="DD/MM/YYYY", key=f"{p}e_data")
        if st.button("Estornar", type="primary", icon=":material/undo:", key=f"{p}e_conf"):
            if executar(lambda: svc.estornar_baixa(baixa["id"], motivo, usuario, dia), "Baixa estornada."):
                st.rerun()

    def limpar(prefixo: str) -> None:
        for chave in [k for k in st.session_state if str(k).startswith(prefixo)]:
            del st.session_state[chave]

    mostrar_aviso()
    st.title(t["titulo"])
    with st.container(horizontal=True, vertical_alignment="bottom"):
        busca = st.text_input("Buscar", key=f"{p}_busca", placeholder=f"{t['Pessoa']} ou descrição")
        status = selecionar_opcao("Status", {"em_aberto": "Em aberto (abertas e vencidas)", "": "Todos",
                                             **svc.STATUS_TITULO},
                                  st.session_state.get(f"{p}_status", "em_aberto"), f"{p}_status")
        origem = selecionar_opcao("Origem", {"": "Todas", **t["origens"]}, st.session_state.get(f"{p}_origem"),
                                  f"{p}_origem")
        de = st.date_input("Vence de", value=None, format="DD/MM/YYYY", key=f"{p}_de")
        ate = st.date_input("Vence até", value=None, format="DD/MM/YYYY", key=f"{p}_ate")

    listar = svc.listar_contas_pagar if tipo == "pagar" else svc.listar_contas_receber
    titulos = listar(busca, None if status in ("", "em_aberto") else status, origem or None, de, ate)
    if status == "em_aberto":
        titulos = [x for x in titulos if x["status"] in ("aberta", "vencida")]
    abertos = [x for x in titulos if x["status"] in ("aberta", "vencida")]
    vencidos = [x for x in titulos if x["status"] == "vencida"]
    pago = "valor_pago" if tipo == "pagar" else "valor_recebido"
    c1, c2, c3 = st.columns(3)
    c1.metric(t["aberto"], formatar_moeda(sum(x["saldo"] for x in abertos)), border=True)
    c2.metric("Vencido", formatar_moeda(sum(x["saldo"] for x in vencidos)), border=True)
    c3.metric("Baixado nos títulos listados", formatar_moeda(sum(x[pago] for x in titulos)), border=True)

    if not titulos:
        st.info(f"Nenhum título encontrado. {t['vazio']}"
                + (" Os já quitados aparecem com o status \"Todos\"." if status == "em_aberto" else ""),
                icon=":material/info:")
        return
    acao = {"aberta": f":material/payments: {t['acao']}", "vencida": f":material/payments: {t['acao']}"}
    indice, clicado, _ = tabela_com_acoes(
        [{"Vencimento": formatar_data(x["vencimento"]), t["Pessoa"]: x[t["pessoa"]], "Descrição": x["descricao"],
          "Origem": t["origens"][x["origem"]], "Valor": formatar_moeda(x["valor"]), "Baixado": formatar_moeda(x[pago]),
          "Saldo": formatar_moeda(x["saldo"]), "Status": svc.STATUS_TITULO[x["status"]]} for x in titulos],
        [acao.get(x["status"]) if edita else None for x in titulos],
        p, f"{t['titulo']} com vencimento, valor, saldo e status", selecionavel=True,
        estilo=lambda df: df.style.apply(
            lambda linha: ["color: #b42318; font-weight: 600" if linha["Status"] == "Vencida" else ""] * len(linha),
            axis=1))
    st.caption(f"Vencidas aparecem em vermelho. \"{t['acao']}\" na linha registra a baixa (total ou parcial); "
               "marcar a linha mostra as baixas do título.")
    if clicado is not None:
        limpar(f"{p}b_")
        dialogo_baixa(titulos[clicado])
    if indice is None:
        return
    titulo = titulos[indice]

    with st.container(border=True):
        st.subheader(f"{titulo[t['pessoa']]}: {titulo['descricao']}")
        baixas = svc.baixas_do_titulo(tipo, titulo["id"])
        if edita and titulo["status"] in ("aberta", "vencida"):
            if st.button(t["acao"], icon=":material/payments:", type="primary", key=f"{p}_baixar"):
                limpar(f"{p}b_")
                dialogo_baixa(titulo)
        if not baixas:
            st.caption("Nenhuma baixa registrada neste título.")
            return
        estornavel = [edita and b["estorno_de"] is None and not b["estornada"] for b in baixas]
        _, estorno, _ = tabela_com_acoes(
            [{"Data": formatar_data(b["data_operacao"]), "Conta": b["conta"],
              "Valor": formatar_moeda(-b["valor"] if b["estorno_de"] else b["valor"]),
              "Tipo": "Estorno" if b["estorno_de"] else ("Baixa estornada" if b["estornada"] else "Baixa"),
              "Motivo": b["motivo"] or "", "Usuário": b["usuario_email"]} for b in baixas],
            [":material/undo: Estornar" if e else None for e in estornavel],
            f"{p}_baixas", f"Baixas do título de {titulo[t['pessoa']]}")
        if estorno is not None:
            limpar(f"{p}e_")
            dialogo_estorno(baixas[estorno])
