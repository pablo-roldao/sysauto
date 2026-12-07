"""Vendas: orçamento com reserva, sinal, aprovação, recusa, cancelamento e recibo
(RN-17 a 24, RN-34). Só interface: toda regra está em services/vendas.py."""

from datetime import date, timedelta
from decimal import Decimal

import pandas as pd
import streamlit as st

from core.auth import usuario_atual
from pages._formularios import formulario_veiculo
from pages._ui import (decimal_ou_zero, executar, formatar_data, formatar_moeda, mostrar_aviso, registros_editor,
                       selecionar_opcao, tabela_simples)
from services import estoque, financeiro, recibo
from services import vendas as svc
from services.erros import RegraNegocioError

sessao = usuario_atual()
usuario = sessao.email
PREFIXO_FORM = "vdf_"  # widgets do formulário (limpos a cada abertura)
FORMAS_EDITOR = {k: n for k, n in svc.FORMAS.items() if k != "troca"}  # a troca tem seção própria


def limpar(*prefixos: str) -> None:
    for chave in [k for k in st.session_state if str(k).startswith(prefixos)]:
        del st.session_state[chave]


# ---------------------------------------------------------------- formulário do orçamento


def editor_acessorios(atuais: list[dict], acessorios: dict[int, dict]) -> list[dict]:
    rotulo = {f"{a['codigo']} - {a['nome']}": id_ for id_, a in acessorios.items()}
    nome = {id_: r for r, id_ in rotulo.items()}
    df = pd.DataFrame({
        "acessorio": pd.Series([nome.get(i["acessorio_id"]) for i in atuais], dtype="object"),
        "quantidade": pd.Series([i["quantidade"] for i in atuais], dtype="Int64"),
        "preco_unitario": pd.Series([float(i["preco_unitario"]) for i in atuais], dtype="float"),
    })
    editado = st.data_editor(
        df, num_rows="dynamic", hide_index=True, key=f"{PREFIXO_FORM}acessorios", width="stretch",
        alt="Acessórios do orçamento",
        column_config={
            "acessorio": st.column_config.SelectboxColumn("Acessório", options=list(rotulo), required=True),
            "quantidade": st.column_config.NumberColumn("Quantidade", min_value=1, step=1, required=True),
            "preco_unitario": st.column_config.NumberColumn("Preço unitário (R$)", min_value=0.01, format="%.2f",
                                                            required=True),
        },
    )
    linhas = [{"acessorio_id": rotulo.get(l["acessorio"]), "quantidade": l["quantidade"],
               "preco_unitario": l["preco_unitario"]} for l in registros_editor(editado)]
    for l in linhas:
        a = acessorios.get(l["acessorio_id"])
        if a and l["quantidade"] and a["saldo"] < l["quantidade"]:
            st.warning(f"{a['codigo']}: saldo atual {a['saldo']}, menor que a quantidade. A aprovação será recusada "
                       "se o saldo não for reposto.", icon=":material/inventory_2:")
    return linhas


def editor_pagamentos(atuais: list[dict], contas: dict[int, str], financeiras: dict[int, str]) -> list[dict]:
    r_forma = {n: k for k, n in FORMAS_EDITOR.items()}
    r_conta = {n: k for k, n in contas.items()}
    r_fin = {n: k for k, n in financeiras.items()}
    df = pd.DataFrame({
        "forma": pd.Series([svc.FORMAS[p["forma"]] for p in atuais], dtype="object"),
        "valor": pd.Series([float(p["valor"]) for p in atuais], dtype="float"),
        "conta": pd.Series([contas.get(p["conta_financeira_id"]) for p in atuais], dtype="object"),
        "parcelas": pd.Series([p["parcelas"] for p in atuais], dtype="Int64"),
        "vencimento": pd.Series([p["primeiro_vencimento"] for p in atuais], dtype="datetime64[ns]"),
        "financeira": pd.Series([financeiras.get(p["fornecedor_id"]) for p in atuais], dtype="object"),
        "retorno": pd.Series([float(p["percentual_retorno"]) if p["percentual_retorno"] is not None else None
                              for p in atuais], dtype="float"),
    })
    editado = st.data_editor(
        df, num_rows="dynamic", hide_index=True, key=f"{PREFIXO_FORM}pagamentos", width="stretch",
        alt="Formas de pagamento do orçamento",
        column_config={
            "forma": st.column_config.SelectboxColumn("Forma *", options=list(r_forma), required=True),
            "valor": st.column_config.NumberColumn("Valor (R$) *", min_value=0.01, format="%.2f", required=True),
            "conta": st.column_config.SelectboxColumn("Conta (à vista)", options=list(r_conta)),
            "parcelas": st.column_config.NumberColumn("Parcelas", min_value=1, max_value=60, step=1),
            "vencimento": st.column_config.DateColumn("1º vencimento", format="DD/MM/YYYY"),
            "financeira": st.column_config.SelectboxColumn("Financeira", options=list(r_fin)),
            "retorno": st.column_config.NumberColumn("Retorno (%)", min_value=0.0, max_value=100.0, format="%.2f"),
        },
    )
    st.caption("À vista: escolha a conta. Cartão e parcelado: parcelas e 1º vencimento. Financiamento: financeira, "
               "% de retorno e quando ela paga (vencimento).")
    return [{"forma": r_forma.get(l["forma"]), "valor": l["valor"], "conta_financeira_id": r_conta.get(l["conta"]),
             "parcelas": l["parcelas"], "primeiro_vencimento": l["vencimento"],
             "fornecedor_id": r_fin.get(l["financeira"]), "percentual_retorno": l["retorno"]}
            for l in registros_editor(editado)]


def secao_troca(troca_atual: dict | None, fichas: dict[int, str]) -> dict | None:
    tem = st.toggle("O cliente dá um veículo na troca", value=troca_atual is not None, key=f"{PREFIXO_FORM}tem_troca")
    if not tem:
        return None
    origem = st.segmented_control("Ficha do usado", ["Ficha cadastrada", "Novo veículo"], required=True,
                                  default="Ficha cadastrada" if troca_atual or fichas else "Novo veículo",
                                  key=f"{PREFIXO_FORM}troca_origem")
    linha: dict = {"forma": "troca"}
    if origem == "Novo veículo":
        linha["veiculo_novo"] = formulario_veiculo(None, prefixo="vt")
    else:
        lista = list(fichas)
        atual = troca_atual["veiculo_id"] if troca_atual else None
        linha["veiculo_id"] = st.selectbox("Ficha do usado (status Cadastrado) *", lista, format_func=fichas.get,
                                           index=lista.index(atual) if atual in lista else None,
                                           placeholder="Selecione", key=f"{PREFIXO_FORM}troca_ficha")
    linha["valor"] = st.number_input("Valor de troca (R$) *", min_value=0.0, step=500.0, format="%.2f",
                                     value=float(troca_atual["valor"]) if troca_atual else 0.0,
                                     key=f"{PREFIXO_FORM}troca_valor",
                                     help="Vira o custo de aquisição do usado. Acima do total, a diferença é devolvida.")
    return linha


@st.dialog("Orçamento", width="large")
def dialogo_orcamento(existente: dict | None) -> None:
    venda = existente["venda"] if existente else None
    st.subheader(f"Orçamento #{venda['id']}" if venda else "Novo orçamento")
    opcoes = svc.opcoes_formulario()
    clientes = {c["id"]: c["nome"] for c in opcoes["clientes"]}
    vendedores = {v["id"]: v["nome"] for v in opcoes["vendedores"]}
    contas = {c["id"]: c["nome"] for c in opcoes["contas"]}
    financeiras = {f["id"]: f["nome"] for f in opcoes["financeiras"]}
    acessorios = {a["id"]: a for a in opcoes["acessorios"]}
    fichas = {f["id"]: f"{f['placa']} - {f['marca']} {f['modelo']} {f['ano_modelo']}" for f in opcoes["fichas"]}
    itens_atuais = existente["itens"] if existente else []
    pag_atuais = [p for p in existente["pagamentos"] if not p["sinal"]] if existente else []
    sinal = venda["sinal"] if venda else Decimal("0")

    # veículos: disponíveis + os já reservados por este orçamento
    no_orcamento = {i["veiculo_id"]: i for i in itens_atuais if i["veiculo_id"]}
    carros = {v["id"]: v for v in opcoes["veiculos"] if v["status"] == "disponivel" or v["id"] in no_orcamento}
    if not clientes or not vendedores:
        st.warning("Cadastre antes o cliente e o vendedor (Cadastros).", icon=":material/person_add:")

    c1, c2, c3, c4 = st.columns([3, 3, 2, 1])
    l_cli, l_ven = list(clientes), list(vendedores)
    cliente = c1.selectbox("Cliente *", l_cli, format_func=clientes.get, placeholder="Selecione",
                           index=l_cli.index(venda["cliente_id"]) if venda and venda["cliente_id"] in l_cli else None,
                           key=f"{PREFIXO_FORM}cliente")
    vendedor = c2.selectbox("Vendedor *", l_ven, format_func=vendedores.get, placeholder="Selecione",
                            index=l_ven.index(venda["vendedor_id"]) if venda and venda["vendedor_id"] in l_ven else None,
                            key=f"{PREFIXO_FORM}vendedor")
    dia = c3.date_input("Data *", value=venda["data_operacao"] if venda else date.today(), max_value=date.today(),
                        format="DD/MM/YYYY", key=f"{PREFIXO_FORM}data")
    validade = c4.number_input("Validade (dias) *", min_value=1, max_value=60, step=1,
                               value=int(venda["validade_dias"]) if venda else 7, key=f"{PREFIXO_FORM}validade")
    st.caption(f"Reserva os veículos até {dia + timedelta(days=int(validade)):%d/%m/%Y}.")

    st.markdown("**Veículos**")
    escolhidos = st.multiselect(
        "Veículos disponíveis", list(carros), default=[v for v in no_orcamento if v in carros],
        format_func=lambda i: f"{carros[i]['placa']} - {carros[i]['veiculo']} {carros[i]['ano_modelo']}",
        placeholder="Escolha um ou mais veículos", key=f"{PREFIXO_FORM}veiculos")
    itens = []
    for veiculo_id in escolhidos:
        carro = carros[veiculo_id]
        atual = no_orcamento.get(veiculo_id)
        preco = st.number_input(f"Preço de {carro['placa']} (R$)", min_value=0.0, step=500.0, format="%.2f",
                                value=float(atual["preco_unitario"] if atual else carro["preco_venda"]),
                                key=f"{PREFIXO_FORM}preco_{veiculo_id}")
        margem = decimal_ou_zero(preco) - carro["custo_acumulado"]
        st.caption(f"Custo total {formatar_moeda(carro['custo_acumulado'])} · margem {formatar_moeda(margem)}"
                   + (" · **abaixo do custo: só um administrador aprova (RN-34)**" if margem < 0 else ""))
        itens.append({"veiculo_id": veiculo_id, "preco_unitario": preco})

    st.markdown("**Acessórios**")
    itens += editor_acessorios([i for i in itens_atuais if i["acessorio_id"]], acessorios)

    st.markdown("**Pagamento**")
    if sinal:
        st.info(f"Sinal já recebido: {formatar_moeda(sinal)} (fica no orçamento e conta no total).",
                icon=":material/payments:")
    pagamentos = editor_pagamentos([p for p in pag_atuais if p["forma"] != "troca"], contas, financeiras)
    troca = secao_troca(next((p for p in pag_atuais if p["forma"] == "troca"), None), fichas)
    if troca:
        pagamentos.append(troca)
    observacoes = st.text_area("Observações", (venda["observacoes"] or "") if venda else "", height=68,
                               key=f"{PREFIXO_FORM}obs")

    total = sum((Decimal(int(i.get("quantidade") or 1)) * decimal_ou_zero(i["preco_unitario"])
                 for i in itens if i.get("preco_unitario")), Decimal("0"))
    pago = sinal + sum((decimal_ou_zero(p.get("valor")) for p in pagamentos), Decimal("0"))
    trocado = decimal_ou_zero(troca["valor"]) if troca else Decimal("0")
    with st.container(horizontal=True):
        st.metric("Total", formatar_moeda(total), border=True)
        st.metric("Pagamentos (com sinal)", formatar_moeda(pago), border=True)
        st.metric("Falta" if pago <= total else "Devolução ao cliente", formatar_moeda(abs(total - pago)), border=True)
    if pago > total and pago - total > trocado:
        st.warning("Os pagamentos passam do total: o excedente só é aceito até o valor da troca.",
                   icon=":material/calculate:")
    elif pago < total:
        st.caption("Dá para salvar o orçamento assim, mas a aprovação exige que os pagamentos fechem com o total.")

    if st.button("Salvar orçamento", type="primary", icon=":material/save:", key=f"{PREFIXO_FORM}salvar"):
        dados = {"cliente_id": cliente, "vendedor_id": vendedor, "data_operacao": dia, "validade_dias": validade,
                 "itens": itens, "pagamentos": pagamentos, "observacoes": observacoes}
        if executar(lambda: svc.salvar_orcamento(venda["id"] if venda else None, dados, usuario),
                    "Orçamento salvo: os veículos estão reservados até o vencimento."):
            limpar(PREFIXO_FORM, "vt_")
            st.rerun()


# ---------------------------------------------------------------- ações


@st.dialog("Registrar sinal")
def dialogo_sinal(venda: dict) -> None:
    contas = {c["id"]: c["nome"] for c in svc.opcoes_formulario()["contas"]}
    st.write(f"Sinal do orçamento **#{venda['id']}** ({venda['cliente']}). Entra no caixa agora e conta no total.")
    c1, c2 = st.columns(2)
    forma = c1.selectbox("Forma *", list(svc.A_VISTA), format_func=svc.A_VISTA.get, key="vds_forma")
    conta = c2.selectbox("Conta *", list(contas), format_func=contas.get, index=None, placeholder="Selecione",
                         key="vds_conta")
    c3, c4 = st.columns(2)
    valor = c3.number_input("Valor (R$) *", min_value=0.0, step=100.0, format="%.2f", key="vds_valor")
    dia = c4.date_input("Data", value=date.today(), min_value=venda["data_operacao"], max_value=date.today(),
                        format="DD/MM/YYYY", key="vds_data")
    if st.button("Registrar sinal", type="primary", icon=":material/payments:", key="vds_salvar"):
        dados = {"forma": forma, "valor": valor, "conta_financeira_id": conta, "data_operacao": dia}
        if executar(lambda: svc.registrar_sinal(venda["id"], dados, usuario), "Sinal registrado no caixa."):
            st.rerun()


@st.dialog("Aprovar venda", width="large")
def dialogo_aprovar(detalhe: dict) -> None:
    venda = detalhe["venda"]
    st.write(f"Aprovar a venda **#{venda['id']}** para **{venda['cliente']}** "
             f"({formatar_moeda(venda['total'])})?")
    carros = [i for i in detalhe["itens"] if i["veiculo_id"]]
    if carros:
        tabela_simples([{"Veículo": f"{i['placa']} - {i['veiculo']}", "Preço": formatar_moeda(i["preco_unitario"]),
                         "Custo total": formatar_moeda(i["custo_veiculo"]), "Margem": formatar_moeda(i["margem"])}
                        for i in carros], "Margem por veículo")
    abaixo = [i["placa"] for i in carros if i["margem"] < 0]
    if abaixo:
        if sessao.perfil == "admin":
            st.warning(f"Venda abaixo do custo ({', '.join(abaixo)}). Como administrador, você pode aprovar (RN-34).",
                       icon=":material/trending_down:")
        else:
            st.error(f"Venda abaixo do custo ({', '.join(abaixo)}): só um administrador pode aprovar (RN-34).",
                     icon=":material/lock:")
    efeitos = [f"veículo {i['placa']} vai para Vendido;" for i in carros]
    efeitos += [f"baixa de {i['quantidade']}x {i['codigo']} no estoque;" for i in detalhe["itens"] if i["acessorio_id"]]
    for p in detalhe["pagamentos"]:
        if p["sinal"]:
            continue
        valor = formatar_moeda(p["valor"])
        if p["forma"] == "cartao":
            efeitos.append(f"{p['parcelas']} conta(s) a receber da operadora somando {valor};")
        elif p["forma"] == "parcelado":
            efeitos.append(f"{p['parcelas']} conta(s) a receber do cliente somando {valor};")
        elif p["forma"] == "financiamento":
            retorno = svc.retorno_financiamento(p["valor"], p["percentual_retorno"])
            efeitos.append(f"conta a receber de {valor} da {p['financeira']}, mais o retorno de "
                           f"{p['percentual_retorno']}% ({formatar_moeda(retorno)});")
        elif p["forma"] == "troca":
            efeitos.append(f"o usado {p['placa_troca']} entra em preparação com custo de {valor};")
        else:
            efeitos.append(f"entrada de {valor} em {p['conta']} ({svc.FORMAS[p['forma']]});")
    st.markdown("Numa única transação:\n" + "\n".join(f"- {e}" for e in efeitos))
    dia = st.date_input("Data da venda", value=min(date.today(), venda["valido_ate"]), min_value=venda["data_operacao"],
                        max_value=min(date.today(), venda["valido_ate"]), format="DD/MM/YYYY", key="vda_data")
    if st.button("Aprovar", type="primary", icon=":material/check:", key="vda_conf_aprovar",
                 disabled=bool(abaixo) and sessao.perfil != "admin"):
        if executar(lambda: svc.aprovar(venda["id"], usuario, dia), f"Venda #{venda['id']} aprovada."):
            st.rerun()


@st.dialog("Recusar orçamento")
def dialogo_recusar(venda: dict) -> None:
    st.write(f"Recusar o orçamento **#{venda['id']}**? Os veículos são liberados"
             + (f" e o sinal de {formatar_moeda(venda['sinal'])} vira conta a pagar de devolução." if venda["sinal"]
                else "."))
    motivo = st.text_input("Motivo", key="vdr_motivo")
    if st.button("Recusar", type="primary", icon=":material/block:", key="vdr_conf"):
        if executar(lambda: svc.recusar(venda["id"], motivo, usuario), f"Orçamento #{venda['id']} recusado."):
            st.rerun()


@st.dialog("Cancelar venda aprovada")
def dialogo_cancelar(venda: dict) -> None:
    st.write(f"Cancelar a venda **#{venda['id']}**? Nada é apagado: os veículos voltam para Disponível, os "
             "acessórios voltam ao estoque, as contas a receber são estornadas, o usado da troca sai do estoque e o "
             "valor já recebido vira conta a pagar de devolução ao cliente.")
    motivo = st.text_input("Motivo *", key="vdc_motivo")
    dia = st.date_input("Data do cancelamento", value=date.today(), min_value=venda["data_venda"],
                        max_value=date.today(), format="DD/MM/YYYY", key="vdc_data")
    if st.button("Cancelar venda", type="primary", icon=":material/undo:", key="vdc_conf"):
        if executar(lambda: svc.cancelar(venda["id"], motivo, usuario, dia), f"Venda #{venda['id']} cancelada."):
            st.rerun()


# ---------------------------------------------------------------- detalhe


def painel(detalhe: dict) -> None:
    venda = detalhe["venda"]
    with st.container(border=True):
        st.subheader(f"Venda #{venda['id']} · {venda['cliente']}")
        datas = (f"orçamento {formatar_data(venda['data_operacao'])}, válido até {formatar_data(venda['valido_ate'])}"
                 + (f", vendida em {formatar_data(venda['data_venda'])}" if venda["data_venda"] else ""))
        st.caption(f"{svc.SITUACOES[venda['situacao']]} · vendedor {venda['vendedor']} · {datas}")
        resumo, efeitos, historico = st.tabs(["Resumo", "Efeitos nos outros módulos", "Histórico"])
        with resumo:
            tabela_simples([{
                "Item": f"{i['placa']} - {i['veiculo']}" if i["veiculo_id"] else f"{i['codigo']} - {i['acessorio']}",
                "Qtd": i["quantidade"], "Preço": formatar_moeda(i["preco_unitario"]),
                "Total": formatar_moeda(i["quantidade"] * i["preco_unitario"]),
                "Custo total": formatar_moeda(i["custo_veiculo"]) if i["veiculo_id"] else "",
                "Margem": formatar_moeda(i["margem"]) if i["veiculo_id"] else "",
            } for i in detalhe["itens"]], "Itens da venda com custo e margem")
            st.markdown("**Pagamentos**")
            tabela_simples([{
                "Forma": svc.FORMAS[p["forma"]] + (" (sinal)" if p["sinal"] else ""),
                "Valor": formatar_moeda(p["valor"]),
                "Detalhe": (p["conta"] or p["financeira"] or (f"{p['placa_troca']} {p['veiculo_troca']}" if p["placa_troca"]
                            else f"{p['parcelas']}x a partir de {formatar_data(p['primeiro_vencimento'])}")),
            } for p in detalhe["pagamentos"]], "Pagamentos da venda")
            st.metric("Total", formatar_moeda(venda["total"]))
            if venda["observacoes"]:
                st.caption(f"Observações: {venda['observacoes']}")
        with efeitos:
            if venda["status"] in ("orcamento", "recusada") and not detalhe["movimentacoes_financeiras"]:
                st.info("Orçamento e venda recusada não geram efeitos (exceto o sinal, que entra no caixa).",
                        icon=":material/info:")
            st.markdown("**Estoque (livro-razão)**")
            tabela_simples([{"Data": formatar_data(m["data_operacao"]), "Tipo": "Entrada" if m["tipo"] == "entrada" else "Saída",
                             "Origem": estoque.ORIGENS[m["origem"]],
                             "Item": m["placa"] or f"{m['acessorio_codigo']} - {m['acessorio_nome']}",
                             "Qtd": m["quantidade"], "Custo": formatar_moeda(m["custo_total"]), "Descrição": m["descricao"]}
                            for m in detalhe["movimentacoes_estoque"]], "Movimentações de estoque da venda")
            st.markdown("**Caixa e bancos**")
            tabela_simples([{"Data": formatar_data(m["data_operacao"]), "Conta": m["conta"],
                             "Tipo": "Entrada" if m["tipo"] == "entrada" else "Saída", "Valor": formatar_moeda(m["valor"]),
                             "Descrição": m["descricao"]} for m in detalhe["movimentacoes_financeiras"]],
                           "Movimentações financeiras da venda")
            st.markdown("**Contas a receber**")
            tabela_simples([{"Vencimento": formatar_data(t["vencimento"]), "Devedor": t["devedor"],
                             "Origem": financeiro.ORIGENS_RECEBER[t["origem"]], "Valor": formatar_moeda(t["valor"]),
                             "Status": financeiro.STATUS_TITULO[t["status"]]} for t in detalhe["contas_receber"]],
                           "Contas a receber da venda")
            st.markdown("**Contas a pagar (devoluções)**")
            tabela_simples([{"Vencimento": formatar_data(t["vencimento"]), "Favorecido": t["favorecido"],
                             "Descrição": t["descricao"], "Valor": formatar_moeda(t["valor"]),
                             "Status": financeiro.STATUS_TITULO[t["status"]]} for t in detalhe["contas_pagar"]],
                           "Devoluções ao cliente")
        with historico:
            tabela_simples([{"Quando": h["created_at"].strftime("%d/%m/%Y %H:%M"),
                             "Data da operação": formatar_data(h["data_operacao"]),
                             "De": svc.STATUS.get(h["status_anterior"], "—"), "Para": svc.STATUS[h["status_novo"]],
                             "Motivo": h["motivo"] or "", "Usuário": h["usuario_email"]} for h in detalhe["historico"]],
                           "Histórico de status da venda")


# ---------------------------------------------------------------- página

mostrar_aviso()
try:
    svc.liberar_reservas_vencidas(usuario)
except RegraNegocioError as erro:
    st.error(str(erro))

st.title("Vendas")
with st.container(horizontal=True, vertical_alignment="bottom"):
    busca = st.text_input("Buscar", key="vd_busca", placeholder="Cliente, vendedor, placa, acessório")
    situacao = selecionar_opcao("Situação", {"": "Todas", **svc.SITUACOES}, st.session_state.get("vd_situacao"),
                                "vd_situacao")
    novo = st.button("Novo orçamento", icon=":material/request_quote:", type="primary", key="vd_novo")

lista = svc.listar(busca, situacao or None)
selecionada = None
if not lista:
    st.info("Nenhuma venda encontrada. Comece por um orçamento: ele reserva os veículos até o vencimento.",
            icon=":material/info:")
else:
    evento = st.dataframe(pd.DataFrame([{
        "Nº": v["id"], "Data": formatar_data(v["data_venda"] or v["data_operacao"]), "Cliente": v["cliente"],
        "Vendedor": v["vendedor"], "Itens": ", ".join(x for x in (v["veiculos"], v["acessorios"]) if x),
        "Total": formatar_moeda(v["total"]), "Sinal": formatar_moeda(v["sinal"]) if v["sinal"] else "",
        "Situação": svc.SITUACOES[v["situacao"]],
    } for v in lista]), hide_index=True, on_select="rerun", selection_mode="single-row", key="vd_tabela",
        alt="Orçamentos e vendas com cliente, itens, total e situação")
    st.caption(f"{len(lista)} registro(s). Selecione uma linha para ver o detalhe e as ações.")
    if evento.selection.rows and evento.selection.rows[0] < len(lista):
        selecionada = lista[evento.selection.rows[0]]

if novo:
    limpar(PREFIXO_FORM, "vt_")
    dialogo_orcamento(None)

if selecionada:
    detalhe = svc.detalhe(selecionada["id"])
    situacao_atual = selecionada["situacao"]
    with st.container(horizontal=True):
        orcamento_valido = situacao_atual == "orcamento"
        if st.button("Editar", icon=":material/edit:", key="vd_editar", disabled=not orcamento_valido):
            limpar(PREFIXO_FORM, "vt_")
            dialogo_orcamento(detalhe)
        if st.button("Registrar sinal", icon=":material/payments:", key="vd_sinal", disabled=not orcamento_valido):
            limpar("vds_")
            dialogo_sinal(selecionada)
        if st.button("Aprovar", icon=":material/check_circle:", key="vd_aprovar", disabled=not orcamento_valido):
            dialogo_aprovar(detalhe)
        if st.button("Recusar", icon=":material/block:", key="vd_recusar",
                     disabled=situacao_atual not in ("orcamento", "vencido")):
            dialogo_recusar(selecionada)
        if st.button("Cancelar venda", icon=":material/undo:", key="vd_cancelar", disabled=situacao_atual != "aprovada"):
            dialogo_cancelar(selecionada)
        if situacao_atual == "aprovada":
            st.download_button("Baixar recibo", data=recibo.gerar_html(svc.recibo(selecionada["id"])),
                               file_name=f"recibo-venda-{selecionada['id']}.html", mime="text/html",
                               icon=":material/receipt:", key="vd_recibo",
                               help="Abra no navegador e imprima (ou salve em PDF).")
    painel(detalhe)
