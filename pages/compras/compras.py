"""Compras de veículos e de acessórios (RN-04 a 08, RN-16). Só interface: toda regra
está em services/compras.py."""

from datetime import date
from decimal import Decimal, InvalidOperation

import pandas as pd
import streamlit as st

from core.auth import usuario_atual
from pages._formularios import formulario_veiculo
from pages._ui import executar, formatar_data, formatar_moeda, mostrar_aviso, selecionar_opcao
from services import compras as svc
from services import financeiro
from services.erros import RegraNegocioError

usuario = usuario_atual().email
PREFIXO_FORM = "cpf_"  # chaves dos widgets do formulário (limpas a cada novo formulário)


# ---------------------------------------------------------------- utilidades


def limpar_formulario() -> None:
    for chave in [k for k in st.session_state if str(k).startswith((PREFIXO_FORM, "cv_"))]:
        del st.session_state[chave]


def registros(df: pd.DataFrame) -> list[dict]:
    """Linhas do data_editor como dicts, com vazios (NaN/NaT) como None."""
    return df.astype(object).where(pd.notna(df), None).to_dict("records")


def decimal(valor) -> Decimal:
    try:
        return Decimal(str(valor)) if valor not in (None, "") else Decimal("0")
    except InvalidOperation:
        return Decimal("0")


def tabela(linhas: list[dict], alt: str) -> None:
    if linhas:
        st.dataframe(pd.DataFrame(linhas), hide_index=True, alt=alt)
    else:
        st.caption("Nada registrado.")


# ---------------------------------------------------------------- formulário (rascunho)


def editor_pagamentos(atuais: list[dict], contas: dict[int, str]) -> list[dict]:
    rotulo_conta = {nome: id_ for id_, nome in contas.items()}
    rotulo_forma = {nome: codigo for codigo, nome in svc.FORMAS.items()}
    df = pd.DataFrame({
        "forma": pd.Series([svc.FORMAS[p["forma"]] for p in atuais], dtype="object"),
        "valor": pd.Series([float(p["valor"]) for p in atuais], dtype="float"),
        "conta": pd.Series([contas.get(p["conta_financeira_id"]) for p in atuais], dtype="object"),
        "parcelas": pd.Series([p["parcelas"] for p in atuais], dtype="Int64"),
        "primeiro_vencimento": pd.Series([p["primeiro_vencimento"] for p in atuais], dtype="datetime64[ns]"),
    })
    editado = st.data_editor(
        df, num_rows="dynamic", hide_index=True, key=f"{PREFIXO_FORM}pagamentos", width="stretch",
        alt="Formas de pagamento da compra",
        column_config={
            "forma": st.column_config.SelectboxColumn("Forma *", options=list(rotulo_forma), required=True),
            "valor": st.column_config.NumberColumn("Valor (R$) *", min_value=0.01, format="%.2f", required=True),
            "conta": st.column_config.SelectboxColumn("Conta (à vista)", options=list(rotulo_conta)),
            "parcelas": st.column_config.NumberColumn("Parcelas", min_value=1, max_value=60, step=1),
            "primeiro_vencimento": st.column_config.DateColumn("1º vencimento", format="DD/MM/YYYY"),
        },
    )
    st.caption("À vista (dinheiro, PIX, transferência): escolha a conta, o valor sai dela na aprovação. "
               "Parcelado: informe parcelas e 1º vencimento, vira contas a pagar ao fornecedor.")
    return [{"forma": rotulo_forma.get(l["forma"]), "valor": l["valor"],
             "conta_financeira_id": rotulo_conta.get(l["conta"]), "parcelas": l["parcelas"],
             "primeiro_vencimento": l["primeiro_vencimento"]} for l in registros(editado)]


def editor_debitos(atuais: list[dict]) -> list[dict]:
    rotulo_tipo = {nome: codigo for codigo, nome in svc.TIPOS_DEBITO.items()}
    df = pd.DataFrame({
        "tipo": pd.Series([svc.TIPOS_DEBITO[d["tipo"]] for d in atuais], dtype="object"),
        "credor": pd.Series([d["credor"] for d in atuais], dtype="object"),
        "descricao": pd.Series([d["descricao"] for d in atuais], dtype="object"),
        "valor": pd.Series([float(d["valor"]) for d in atuais], dtype="float"),
        "descontado": pd.Series([d["descontado"] for d in atuais], dtype="bool"),
        "vencimento": pd.Series([d["vencimento"] for d in atuais], dtype="datetime64[ns]"),
    })
    editado = st.data_editor(
        df, num_rows="dynamic", hide_index=True, key=f"{PREFIXO_FORM}debitos", width="stretch",
        alt="Débitos do veículo informados na compra",
        column_config={
            "tipo": st.column_config.SelectboxColumn("Tipo *", options=list(rotulo_tipo), required=True),
            "credor": st.column_config.TextColumn("Credor *", help="Banco do gravame, DETRAN..."),
            "descricao": st.column_config.TextColumn("Descrição"),
            "valor": st.column_config.NumberColumn("Valor (R$) *", min_value=0.01, format="%.2f"),
            "descontado": st.column_config.CheckboxColumn("Descontar do vendedor", default=True),
            "vencimento": st.column_config.DateColumn("Vencimento", format="DD/MM/YYYY"),
        },
    )
    st.caption("Descontado: abate do valor pago ao vendedor e vira conta a pagar ao credor. "
               "Não descontado: fica só registrado.")
    return [{**l, "tipo": rotulo_tipo.get(l["tipo"])} for l in registros(editado)]


def editor_itens(atuais: list[dict], acessorios: dict[int, str]) -> list[dict]:
    rotulo = {nome: id_ for id_, nome in acessorios.items()}
    df = pd.DataFrame({
        "acessorio": pd.Series([acessorios.get(i["acessorio_id"]) for i in atuais], dtype="object"),
        "quantidade": pd.Series([i["quantidade"] for i in atuais], dtype="Int64"),
        "custo_unitario": pd.Series([float(i["custo_unitario"]) for i in atuais], dtype="float"),
    })
    editado = st.data_editor(
        df, num_rows="dynamic", hide_index=True, key=f"{PREFIXO_FORM}itens", width="stretch",
        alt="Itens da compra de acessórios",
        column_config={
            "acessorio": st.column_config.SelectboxColumn("Acessório *", options=list(rotulo), required=True),
            "quantidade": st.column_config.NumberColumn("Quantidade *", min_value=1, step=1, required=True),
            "custo_unitario": st.column_config.NumberColumn("Custo unitário (R$) *", min_value=0.01, format="%.2f",
                                                            required=True),
        },
    )
    return [{"acessorio_id": rotulo.get(l["acessorio"]), "quantidade": l["quantidade"],
             "custo_unitario": l["custo_unitario"]} for l in registros(editado)]


def mostrar_resumo(bruto: Decimal, debitos: list[dict], pagamentos: list[dict]) -> None:
    valores = svc.resumo_valores(
        bruto,
        [{"valor": decimal(d.get("valor")), "descontado": bool(d.get("descontado"))} for d in debitos],
        [{"valor": decimal(p.get("valor"))} for p in pagamentos],
    )
    with st.container(horizontal=True):
        st.metric("Valor bruto", formatar_moeda(valores["bruto"]), border=True)
        st.metric("Débitos descontados", formatar_moeda(valores["descontos"]), border=True)
        st.metric("Líquido a pagar", formatar_moeda(valores["liquido"]), border=True)
        st.metric("Pagamentos", formatar_moeda(valores["pago"]), border=True)
    if valores["falta"] != 0:
        st.warning(f"Os pagamentos ainda não fecham com o líquido: diferença de {formatar_moeda(valores['falta'])}. "
                   "Dá para salvar o rascunho assim, mas não para aprovar.", icon=":material/calculate:")


@st.dialog("Compra", width="large")
def dialogo_formulario(tipo: str, existente: dict | None) -> None:
    compra = existente["compra"] if existente else None
    st.subheader(("Editar" if compra else "Nova") + f" compra de {svc.TIPOS[tipo].lower()}"
                 + (f" #{compra['id']}" if compra else ""))
    try:
        opcoes = svc.opcoes_formulario(tipo)
    except RegraNegocioError as erro:
        st.error(str(erro))
        return
    fornecedores = {f["id"]: f"{f['nome']}" for f in opcoes["fornecedores"]}
    contas = {c["id"]: c["nome"] for c in opcoes["contas"]}
    if not fornecedores:
        rotulo = "vendedor particular" if tipo == "veiculo" else "fornecedor do tipo acessórios"
        st.warning(f"Cadastre antes um {rotulo} em Cadastros > Fornecedores.", icon=":material/person_add:")
    if not contas:
        st.info("Nenhuma conta financeira ativa: pagamentos à vista precisam de uma (Financeiro > Contas financeiras).",
                icon=":material/account_balance:")

    c1, c2 = st.columns([3, 1])
    lista_forn = list(fornecedores)
    fornecedor_id = c1.selectbox(
        "Vendedor particular *" if tipo == "veiculo" else "Fornecedor *", lista_forn, format_func=fornecedores.get,
        index=lista_forn.index(compra["fornecedor_id"]) if compra and compra["fornecedor_id"] in lista_forn else None,
        placeholder="Selecione", key=f"{PREFIXO_FORM}fornecedor")
    data_compra = c2.date_input("Data da compra *", value=compra["data_operacao"] if compra else date.today(),
                                max_value=date.today(), format="DD/MM/YYYY", key=f"{PREFIXO_FORM}data")

    dados = {"tipo": tipo, "fornecedor_id": fornecedor_id, "data_operacao": data_compra}
    if tipo == "veiculo":
        st.markdown("**Veículo**")
        fichas = {v["id"]: f"{v['placa']} - {v['marca']} {v['modelo']} {v['ano_modelo']}" for v in opcoes["fichas"]}
        origem = st.segmented_control(
            "Origem da ficha", ["Ficha cadastrada", "Novo veículo"], default="Ficha cadastrada" if compra else
            ("Ficha cadastrada" if fichas else "Novo veículo"), required=True, key=f"{PREFIXO_FORM}origem")
        if origem == "Novo veículo":
            dados["veiculo_novo"] = formulario_veiculo(None, prefixo="cv")
        else:
            lista_fichas = list(fichas)
            dados["veiculo_id"] = st.selectbox(
                "Ficha do veículo (status Cadastrado) *", lista_fichas, format_func=fichas.get,
                index=lista_fichas.index(compra["veiculo_id"]) if compra and compra["veiculo_id"] in lista_fichas
                else None, placeholder="Selecione", key=f"{PREFIXO_FORM}ficha")
        dados["valor_veiculo"] = st.number_input(
            "Valor de compra do veículo (R$) *", min_value=0.0, step=500.0, format="%.2f",
            value=float(compra["valor_veiculo"]) if compra else 0.0, key=f"{PREFIXO_FORM}valor")
        st.markdown("**Débitos do veículo**")
        dados["debitos"] = editor_debitos(existente["debitos"] if existente else [])
        bruto = decimal(dados["valor_veiculo"])
    else:
        st.markdown("**Itens**")
        acessorios = {a["id"]: f"{a['codigo']} - {a['nome']}" for a in opcoes["acessorios"]}
        dados["itens"] = editor_itens(existente["itens"] if existente else [], acessorios)
        dados["debitos"] = []
        bruto = sum((decimal(i["quantidade"]) * decimal(i["custo_unitario"]) for i in dados["itens"]
                     if i["quantidade"] and i["custo_unitario"]), Decimal("0"))

    st.markdown("**Pagamento**")
    dados["pagamentos"] = editor_pagamentos(existente["pagamentos"] if existente else [], contas)
    dados["observacoes"] = st.text_area("Observações", (compra["observacoes"] or "") if compra else "",
                                        key=f"{PREFIXO_FORM}obs", height=68)
    mostrar_resumo(bruto, dados["debitos"], dados["pagamentos"])

    if st.button("Salvar rascunho", type="primary", icon=":material/save:", key=f"{PREFIXO_FORM}salvar"):
        if executar(lambda: svc.salvar_rascunho(compra["id"] if compra else None, dados, usuario),
                    "Rascunho salvo. Confira e aprove a compra para gerar os efeitos."):
            limpar_formulario()
            st.rerun()


# ---------------------------------------------------------------- ações


@st.dialog("Aprovar compra")
def dialogo_aprovar(detalhe: dict) -> None:
    compra = detalhe["compra"]
    st.write(f"Aprovar a compra **#{compra['id']}** de **{compra['fornecedor']}**?")
    efeitos = []
    if compra["tipo"] == "veiculo":
        efeitos.append(f"o veículo {compra['placa']} entra no estoque em preparação, com custo de "
                       f"{formatar_moeda(compra['valor_veiculo'])};")
    else:
        efeitos.append("os itens entram no estoque e atualizam o custo médio;")
    for p in detalhe["pagamentos"]:
        if p["forma"] == "parcelado":
            efeitos.append(f"{p['parcelas']} conta(s) a pagar ao fornecedor somando {formatar_moeda(p['valor'])};")
        else:
            efeitos.append(f"saída de {formatar_moeda(p['valor'])} da conta {p['conta']} ({svc.FORMAS[p['forma']]});")
    for d in detalhe["debitos"]:
        if d["descontado"]:
            efeitos.append(f"conta a pagar de {formatar_moeda(d['valor'])} a {d['credor']} "
                           f"({svc.TIPOS_DEBITO[d['tipo']]}).")
    st.markdown("Numa única transação:\n" + "\n".join(f"- {e}" for e in efeitos))
    st.caption("Depois de aprovada, a compra não é mais editada: correção só por cancelamento (estorno).")
    with st.container(horizontal=True):
        if st.button("Aprovar", type="primary", icon=":material/check:", key="cp_conf_aprovar"):
            if executar(lambda: svc.aprovar(compra["id"], usuario), f"Compra #{compra['id']} aprovada."):
                st.rerun()
        if st.button("Voltar", key="cp_voltar_aprovar"):
            st.rerun()


@st.dialog("Recusar compra")
def dialogo_recusar(compra: dict) -> None:
    st.write(f"Recusar o rascunho **#{compra['id']}**? Ele fica no histórico, sem efeito nenhum.")
    motivo = st.text_input("Motivo", key="cp_motivo_recusa")
    if st.button("Recusar", type="primary", icon=":material/block:", key="cp_conf_recusar"):
        if executar(lambda: svc.recusar(compra["id"], motivo, usuario), f"Compra #{compra['id']} recusada."):
            st.rerun()


@st.dialog("Cancelar compra aprovada")
def dialogo_cancelar(compra: dict) -> None:
    st.write(f"Cancelar a compra **#{compra['id']}**? Nada é apagado: são lançados estornos no estoque, "
             "no caixa e nas contas a pagar, e o veículo volta a Cadastrado.")
    motivo = st.text_input("Motivo *", key="cp_motivo_cancel")
    data_cancel = st.date_input("Data do cancelamento", value=date.today(), min_value=compra["data_operacao"],
                                max_value=date.today(), format="DD/MM/YYYY", key="cp_data_cancel")
    if st.button("Cancelar compra", type="primary", icon=":material/undo:", key="cp_conf_cancelar"):
        if executar(lambda: svc.cancelar(compra["id"], motivo, usuario, data_cancel),
                    f"Compra #{compra['id']} cancelada com estornos."):
            st.rerun()


# ---------------------------------------------------------------- detalhe


def painel_detalhe(detalhe: dict) -> None:
    compra = detalhe["compra"]
    with st.container(border=True):
        titulo = (f"Compra #{compra['id']} · {compra['veiculo']} {compra['placa']}" if compra["tipo"] == "veiculo"
                  else f"Compra #{compra['id']} · acessórios")
        st.subheader(titulo)
        st.caption(f"{compra['fornecedor']} · {formatar_data(compra['data_operacao'])} · "
                   f"{svc.STATUS[compra['status']]} · registrada por {compra['usuario_email']}")
        resumo, efeitos, historico = st.tabs(["Resumo", "Efeitos nos outros módulos", "Histórico"])
        with resumo:
            if compra["tipo"] == "acessorios":
                tabela([{"Item": f"{i['codigo']} - {i['nome']}", "Quantidade": i["quantidade"],
                         "Custo unitário": formatar_moeda(i["custo_unitario"]),
                         "Total": formatar_moeda(i["quantidade"] * i["custo_unitario"])} for i in detalhe["itens"]],
                       "Itens da compra")
            else:
                st.markdown("**Débitos**")
                tabela([{"Tipo": svc.TIPOS_DEBITO[d["tipo"]], "Credor": d["credor"], "Valor": formatar_moeda(d["valor"]),
                         "Descontado": "Sim" if d["descontado"] else "Não (informativo)",
                         "Vencimento": formatar_data(d["vencimento"])} for d in detalhe["debitos"]],
                       "Débitos do veículo")
            st.markdown("**Pagamentos**")
            tabela([{"Forma": svc.FORMAS[p["forma"]], "Valor": formatar_moeda(p["valor"]), "Conta": p["conta"] or "",
                     "Parcelas": p["parcelas"] or "", "1º vencimento": formatar_data(p["primeiro_vencimento"])}
                    for p in detalhe["pagamentos"]], "Pagamentos da compra")
            if compra["observacoes"]:
                st.caption(f"Observações: {compra['observacoes']}")
        with efeitos:
            if compra["status"] in ("rascunho", "recusada"):
                st.info("Rascunho e compra recusada não geram efeitos. Eles aparecem aqui depois da aprovação.",
                        icon=":material/info:")
            st.markdown("**Estoque (livro-razão)**")
            tabela([{"Data": formatar_data(m["data_operacao"]), "Tipo": "Entrada" if m["tipo"] == "entrada" else "Saída",
                     "Item": m["placa"] or f"{m['acessorio_codigo']} - {m['acessorio_nome']}",
                     "Qtd": m["quantidade"], "Custo total": formatar_moeda(m["custo_total"]),
                     "Descrição": m["descricao"]} for m in detalhe["movimentacoes_estoque"]],
                   "Movimentações de estoque geradas pela compra")
            st.markdown("**Caixa e bancos**")
            tabela([{"Data": formatar_data(m["data_operacao"]), "Conta": m["conta"],
                     "Tipo": "Entrada" if m["tipo"] == "entrada" else "Saída", "Valor": formatar_moeda(m["valor"]),
                     "Descrição": m["descricao"]} for m in detalhe["movimentacoes_financeiras"]],
                   "Movimentações financeiras geradas pela compra")
            st.markdown("**Contas a pagar**")
            tabela([{"Vencimento": formatar_data(t["vencimento"]), "Favorecido": t["favorecido"],
                     "Descrição": t["descricao"], "Valor": formatar_moeda(t["valor"]),
                     "Status": financeiro.STATUS_TITULO[t["status"]]} for t in detalhe["contas_pagar"]],
                   "Contas a pagar geradas pela compra")
        with historico:
            tabela([{"Quando": h["created_at"].strftime("%d/%m/%Y %H:%M"), "Data da operação": formatar_data(h["data_operacao"]),
                     "De": svc.STATUS.get(h["status_anterior"], "—"), "Para": svc.STATUS[h["status_novo"]],
                     "Motivo": h["motivo"] or "", "Usuário": h["usuario_email"]} for h in detalhe["historico"]],
                   "Histórico de status da compra")


# ---------------------------------------------------------------- página

mostrar_aviso()
st.title("Compras")
with st.container(horizontal=True, vertical_alignment="bottom"):
    busca = st.text_input("Buscar", key="cp_busca", placeholder="Fornecedor, placa, modelo, item")
    status = selecionar_opcao("Status", {"": "Todos", **svc.STATUS}, st.session_state.get("cp_filtro_status"),
                              "cp_filtro_status")
    tipo = selecionar_opcao("Tipo", {"": "Todos", **svc.TIPOS}, st.session_state.get("cp_filtro_tipo"),
                            "cp_filtro_tipo")

with st.container(horizontal=True):
    nova_veiculo = st.button("Nova compra de veículo", icon=":material/directions_car:", type="primary",
                             key="cp_nova_veiculo")
    nova_acessorios = st.button("Nova compra de acessórios", icon=":material/build:", key="cp_nova_acessorios")

compras = svc.listar(busca, status or None, tipo or None)
selecionada = None
if not compras:
    st.info("Nenhuma compra encontrada.", icon=":material/info:")
else:
    evento = st.dataframe(
        pd.DataFrame([{
            "Nº": c["id"], "Data": formatar_data(c["data_operacao"]), "Tipo": svc.TIPOS[c["tipo"]],
            "Fornecedor": c["fornecedor"],
            "Veículo / itens": f"{c['placa']} - {c['veiculo']}" if c["tipo"] == "veiculo" else (c["itens"] or ""),
            "Valor bruto": formatar_moeda(c["valor_bruto"]), "Descontos": formatar_moeda(c["descontos"]),
            "Líquido": formatar_moeda(c["valor_bruto"] - c["descontos"]), "Status": svc.STATUS[c["status"]],
        } for c in compras]),
        hide_index=True, on_select="rerun", selection_mode="single-row", key="cp_tabela",
        alt="Compras de veículos e acessórios",
    )
    st.caption(f"{len(compras)} compra(s). Selecione uma linha para ver o detalhe e as ações.")
    if evento.selection.rows and evento.selection.rows[0] < len(compras):
        selecionada = compras[evento.selection.rows[0]]

if nova_veiculo or nova_acessorios:
    limpar_formulario()
    dialogo_formulario("veiculo" if nova_veiculo else "acessorios", None)

if selecionada:
    detalhe = svc.detalhe(selecionada["id"])
    situacao = selecionada["status"]
    with st.container(horizontal=True):
        editar = st.button("Editar", icon=":material/edit:", key="cp_editar", disabled=situacao != "rascunho")
        aprovar = st.button("Aprovar", icon=":material/check_circle:", key="cp_aprovar",
                            disabled=situacao != "rascunho")
        recusar = st.button("Recusar", icon=":material/block:", key="cp_recusar", disabled=situacao != "rascunho")
        cancelar = st.button("Cancelar compra", icon=":material/undo:", key="cp_cancelar",
                             disabled=situacao != "aprovada")
    if editar:
        limpar_formulario()
        dialogo_formulario(selecionada["tipo"], detalhe)
    elif aprovar:
        dialogo_aprovar(detalhe)
    elif recusar:
        dialogo_recusar(selecionada)
    elif cancelar:
        dialogo_cancelar(selecionada)
    painel_detalhe(detalhe)
