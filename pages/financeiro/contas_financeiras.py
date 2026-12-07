"""Contas financeiras (caixa e bancos). O saldo é a soma das movimentações (RN-25): aporte
ou saldo inicial e transferência entram como movimentação, com estorno; extrato por conta."""

from datetime import date, timedelta

import streamlit as st

from core.auth import usuario_atual
from pages._ui import Crud, executar, formatar_data, formatar_moeda, selecionar_opcao, tabela_simples
from services import financeiro as svc
from services.permissoes import pode_editar

sessao = usuario_atual()
usuario = sessao.email
edita = pode_editar(sessao.perfil, "contas_financeiras")


def limpar(prefixo: str) -> None:
    for chave in [k for k in st.session_state if str(k).startswith(prefixo)]:
        del st.session_state[chave]


def formulario(r: dict | None) -> dict:
    r = r or {}
    c1, c2 = st.columns([3, 1])
    nome = c1.text_input("Nome *", r.get("nome") or "", key="cf_nome", placeholder="Caixa, Banco do Brasil...")
    with c2:
        tipo = selecionar_opcao("Tipo *", svc.TIPOS_CONTA, r.get("tipo"), "cf_tipo")
    c3, c4, c5 = st.columns(3)
    banco = c3.text_input("Banco", r.get("banco") or "", key="cf_banco")
    agencia = c4.text_input("Agência", r.get("agencia") or "", key="cf_agencia")
    conta = c5.text_input("Conta", r.get("conta") or "", key="cf_conta")
    st.caption("O saldo não é digitado: para o saldo inicial, use **Aporte / saldo inicial** depois de criar a conta.")
    return {"nome": nome, "tipo": tipo, "banco": banco, "agencia": agencia, "conta": conta}


def _contas() -> dict[int, str]:
    return {c["id"]: f"{c['nome']} ({formatar_moeda(c['saldo'])})" for c in svc.listar_contas()}


@st.dialog("Aporte / saldo inicial")
def dialogo_aporte() -> None:
    contas = _contas()
    st.write("Entrada de dinheiro que não vem de venda: capital dos sócios ou o saldo com que a conta começa.")
    c1, c2 = st.columns(2)
    conta = c1.selectbox("Conta *", list(contas), format_func=contas.get, index=None, placeholder="Selecione",
                         key="ap_conta")
    valor = c2.number_input("Valor (R$) *", min_value=0.0, step=1000.0, format="%.2f", key="ap_valor")
    c3, c4 = st.columns(2)
    descricao = c3.text_input("Descrição", placeholder="Saldo inicial, aporte dos sócios...", key="ap_descricao")
    dia = c4.date_input("Data", value=date.today(), max_value=date.today(), format="DD/MM/YYYY", key="ap_data")
    if st.button("Lançar aporte", type="primary", icon=":material/savings:", key="ap_salvar"):
        if executar(lambda: svc.registrar_aporte(conta, valor, descricao, usuario, dia), "Aporte lançado."):
            st.rerun()


@st.dialog("Transferência entre contas")
def dialogo_transferencia() -> None:
    contas = _contas()
    c1, c2 = st.columns(2)
    origem = c1.selectbox("De *", list(contas), format_func=contas.get, index=None, placeholder="Selecione",
                          key="tr_origem")
    destino = c2.selectbox("Para *", list(contas), format_func=contas.get, index=None, placeholder="Selecione",
                           key="tr_destino")
    c3, c4 = st.columns(2)
    valor = c3.number_input("Valor (R$) *", min_value=0.0, step=100.0, format="%.2f", key="tr_valor")
    dia = c4.date_input("Data", value=date.today(), max_value=date.today(), format="DD/MM/YYYY", key="tr_data")
    descricao = st.text_input("Descrição", placeholder="Depósito do caixa no banco...", key="tr_descricao")
    if st.button("Transferir", type="primary", icon=":material/swap_horiz:", key="tr_salvar"):
        if executar(lambda: svc.transferir(origem, destino, valor, descricao, usuario, dia), "Transferência lançada."):
            st.rerun()


@st.dialog("Estornar lançamento")
def dialogo_estorno(movimento: dict) -> None:
    st.write(f"Estornar **{svc.ORIGENS_MOVIMENTO[movimento['origem']].lower()}** de "
             f"{formatar_moeda(movimento['valor'])} em {formatar_data(movimento['data_operacao'])}? "
             "Nada é apagado: entra o lançamento contrário em cada conta envolvida.")
    motivo = st.text_input("Motivo *", key="eo_motivo")
    dia = st.date_input("Data do estorno", value=date.today(), min_value=movimento["data_operacao"],
                        max_value=date.today(), format="DD/MM/YYYY", key="eo_data")
    if st.button("Estornar", type="primary", icon=":material/undo:", key="eo_conf"):
        if executar(lambda: svc.estornar_operacao(movimento["documento_id"], motivo, usuario, dia),
                    "Lançamento estornado."):
            st.rerun()


def acoes() -> None:
    if not edita:
        return
    with st.container(horizontal=True):
        if st.button("Aporte / saldo inicial", icon=":material/savings:", key="cf_aporte"):
            limpar("ap_")
            dialogo_aporte()
        if st.button("Transferência", icon=":material/swap_horiz:", key="cf_transferir"):
            limpar("tr_")
            dialogo_transferencia()


def extrato(conta: dict) -> None:
    with st.container(border=True):
        st.subheader(f"Extrato: {conta['nome']}")
        with st.container(horizontal=True, vertical_alignment="bottom"):
            inicio = st.date_input("De", value=date.today() - timedelta(days=30), format="DD/MM/YYYY", key="cf_ext_de")
            fim = st.date_input("Até", value=date.today(), format="DD/MM/YYYY", key="cf_ext_ate")
        movimentos = svc.extrato(conta["id"], inicio, fim)
        tabela_simples([{"Data": formatar_data(m["data_operacao"]), "Origem": svc.ORIGENS_MOVIMENTO[m["origem"]],
                         "Descrição": m["descricao"],
                         "Entrada": formatar_moeda(m["valor"]) if m["tipo"] == "entrada" else "",
                         "Saída": formatar_moeda(m["valor"]) if m["tipo"] == "saida" else "",
                         "Saldo": formatar_moeda(m["saldo_corrido"]),
                         "Estorno": "Sim" if m["estorno_de"] else ""} for m in movimentos],
                       f"Extrato da conta {conta['nome']} com saldo corrido")
        estornaveis = {m["documento_id"]: m for m in movimentos
                       if m["origem"] in ("aporte", "transferencia") and m["estorno_de"] is None
                       and not any(x["estorno_de"] == m["id"] for x in movimentos)}
        if edita and estornaveis:
            with st.container(horizontal=True, vertical_alignment="bottom"):
                escolha = st.selectbox(
                    "Aporte ou transferência a estornar", list(estornaveis), index=None, placeholder="Escolha",
                    format_func=lambda d: f"{formatar_data(estornaveis[d]['data_operacao'])} - "
                                          f"{estornaveis[d]['descricao']} ({formatar_moeda(estornaveis[d]['valor'])})",
                    key="cf_estornar_escolha")
                if st.button("Estornar", icon=":material/undo:", key="cf_estornar", disabled=escolha is None):
                    limpar("eo_")
                    dialogo_estorno(estornaveis[escolha])


Crud(
    chave="contas_financeiras",
    titulo="Contas financeiras",
    nome_singular="conta",
    colunas={"nome": "Nome", "tipo": "Tipo", "banco": "Banco", "agencia": "Agência", "conta": "Conta",
             "saldo": "Saldo"},
    formatadores={"tipo": svc.TIPOS_CONTA.get, "saldo": formatar_moeda},
    carregar=lambda busca, inativos: svc.listar_contas(busca, inativos),
    formulario=formulario,
    criar=lambda d: svc.criar_conta(d, usuario),
    editar=lambda id_, d: svc.editar_conta(id_, d, usuario),
    excluir=lambda id_: svc.excluir_conta(id_, usuario),
    reativar=lambda id_: svc.reativar_conta(id_, usuario),
    filtros_extras=acoes,
    detalhe=extrato,
    somente_leitura=not edita,
).render()
