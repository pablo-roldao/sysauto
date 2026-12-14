"""Vendas: venda fechada num formulário só, ou orçamento com reserva e sinal que depois vira
venda; recusa, cancelamento e recibo (RN-17 a 24, RN-34). Só interface: toda regra está em
services/vendas.py."""

from datetime import date, timedelta
from decimal import Decimal

import streamlit as st

from core.auth import usuario_atual
from pages._blocos import (aplicar_pendente, itens_acessorios, limpar_blocos, novo_cliente, novo_vendedor_loja,
                           pagamento)
from pages._formularios import formulario_veiculo
from pages._ui import (decimal_ou_zero, executar, formatar_data, formatar_moeda, mostrar_aviso, proximo_passo,
                       selecionar_opcao, tabela_com_acoes, tabela_simples)
from services import estoque, financeiro, recibo
from services import vendas as svc
from services.erros import RegraNegocioError

sessao = usuario_atual()
usuario = sessao.email
PREFIXO_FORM = "vdf_"  # widgets do formulário (limpos a cada abertura)
FORMAS_BLOCOS = {k: n for k, n in svc.FORMAS.items() if k != "troca"}  # a troca tem seção própria


def limpar_formulario() -> None:
    limpar_blocos(PREFIXO_FORM, "vt_", "rc_", "rl_", "_novo_vdf_", "_novo_vt_")


# ---------------------------------------------------------------- formulário


def secao_troca(troca_atual: dict | None, fichas: dict[int, str]) -> dict | None:
    tem = st.toggle("O cliente dá um veículo na troca", value=troca_atual is not None, key=f"{PREFIXO_FORM}tem_troca")
    if not tem:
        return None
    linha: dict = {"forma": "troca"}
    origem = "Novo veículo"
    if fichas:
        origem = st.segmented_control("Ficha do usado", ["Novo veículo", "Ficha cadastrada"], required=True,
                                      default="Ficha cadastrada" if troca_atual else "Novo veículo",
                                      key=f"{PREFIXO_FORM}troca_origem")
    if origem == "Novo veículo":
        linha["veiculo_novo"] = formulario_veiculo(None, prefixo="vt", usuario=usuario)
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


def efeitos_previstos(carros: list[dict], acessorios: list[dict], pagamentos: list[dict], contas: dict[int, str],
                      financeiras: dict[int, str]) -> list[str]:
    """O que fechar a venda gera nos outros módulos (mostrado antes de confirmar)."""
    efeitos = [f"o veículo {c['placa']} vai para Vendido;" for c in carros]
    efeitos += [f"baixa de {a['quantidade']}x {a['codigo']} no estoque;" for a in acessorios]
    for p in pagamentos:
        valor = formatar_moeda(decimal_ou_zero(p.get("valor")))
        if p["forma"] == "cartao":
            efeitos.append(f"{p.get('parcelas') or 1} conta(s) a receber da operadora somando {valor};")
        elif p["forma"] == "parcelado":
            efeitos.append(f"{p.get('parcelas') or 1} conta(s) a receber do cliente somando {valor};")
        elif p["forma"] == "financiamento":
            efeitos.append(f"conta a receber de {valor} da {financeiras.get(p.get('fornecedor_id'), 'financeira')}, "
                           f"mais o retorno de {p.get('percentual_retorno') or 0}%;")
        elif p["forma"] == "troca":
            efeitos.append(f"o usado entra no estoque, em preparação, com custo de {valor};")
        else:
            efeitos.append(f"entrada de {valor} em {contas.get(p.get('conta_financeira_id'), 'conta a escolher')} "
                           f"({svc.FORMAS[p['forma']]});")
    return efeitos


@st.dialog("Venda", width="large")
def dialogo_venda(existente: dict | None) -> None:
    """Nova venda (fechada na hora ou salva como orçamento) ou edição de um orçamento aberto."""
    venda = existente["venda"] if existente else None
    st.subheader(f"Orçamento #{venda['id']}" if venda else "Nova venda")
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

    st.markdown("**1. Cliente e vendedor**")
    chave_cli, chave_ven = f"{PREFIXO_FORM}cliente", f"{PREFIXO_FORM}vendedor"
    aplicar_pendente(chave_cli)
    aplicar_pendente(chave_ven)
    c1, c2, c3 = st.columns([3, 3, 2])
    l_cli, l_ven = list(clientes), list(vendedores)
    cliente = c1.selectbox("Cliente *", l_cli, format_func=clientes.get, placeholder="Selecione",
                           index=l_cli.index(venda["cliente_id"]) if venda and venda["cliente_id"] in l_cli else None,
                           key=chave_cli)
    indice_ven = (l_ven.index(venda["vendedor_id"]) if venda and venda["vendedor_id"] in l_ven
                  else 0 if len(l_ven) == 1 and chave_ven not in st.session_state else None)
    vendedor = c2.selectbox("Vendedor *", l_ven, format_func=vendedores.get, placeholder="Selecione",
                            index=indice_ven, key=chave_ven)
    dia = c3.date_input("Data *", value=venda["data_operacao"] if venda else date.today(), max_value=date.today(),
                        format="DD/MM/YYYY", key=f"{PREFIXO_FORM}data")
    novo_cliente(usuario, chave_cli, aberto=not clientes)
    if not vendedores:
        novo_vendedor_loja(usuario, chave_ven, aberto=True)

    st.markdown("**2. Veículos e acessórios**")
    if not carros:
        st.warning("Nenhum veículo disponível. Um carro comprado fica disponível depois de liberado em Preparação.",
                   icon=":material/directions_car:")
    escolhidos = st.multiselect(
        "Veículos disponíveis", list(carros), default=[v for v in no_orcamento if v in carros],
        format_func=lambda i: f"{carros[i]['placa']} - {carros[i]['veiculo']} {carros[i]['ano_modelo']}",
        placeholder="Escolha um ou mais veículos", key=f"{PREFIXO_FORM}veiculos")
    itens = []
    abaixo_do_custo = []
    for veiculo_id in escolhidos:
        carro = carros[veiculo_id]
        atual = no_orcamento.get(veiculo_id)
        c1, c2 = st.columns([2, 3], vertical_alignment="bottom")
        preco = c1.number_input(f"Preço de {carro['placa']} (R$)", min_value=0.0, step=500.0, format="%.2f",
                                value=float(atual["preco_unitario"] if atual else carro["preco_venda"]),
                                key=f"{PREFIXO_FORM}preco_{veiculo_id}")
        margem = decimal_ou_zero(preco) - carro["custo_acumulado"]
        c2.caption(f"Custo total {formatar_moeda(carro['custo_acumulado'])} · margem {formatar_moeda(margem)}"
                   + (" · abaixo do custo" if margem < 0 else ""))
        if margem < 0:
            abaixo_do_custo.append(carro["placa"])
        itens.append({"veiculo_id": veiculo_id, "preco_unitario": preco})
    itens_acess = itens_acessorios(f"{PREFIXO_FORM}acess", acessorios, "preco_unitario", "Preço unitário (R$)",
                                   lambda a: a["preco_venda"],
                                   atuais=[i for i in itens_atuais if i["acessorio_id"]], avisar_saldo=True)
    itens += itens_acess

    st.markdown("**3. Pagamento**")
    total = sum((Decimal(int(i.get("quantidade") or 1)) * decimal_ou_zero(i["preco_unitario"])
                 for i in itens if i.get("veiculo_id") or i.get("acessorio_id")), Decimal("0"))
    troca = secao_troca(next((p for p in pag_atuais if p["forma"] == "troca"), None), fichas)
    trocado = decimal_ou_zero(troca["valor"]) if troca else Decimal("0")
    if sinal:
        st.info(f"Sinal já recebido: {formatar_moeda(sinal)} (conta no total).", icon=":material/payments:")
    restante = total - sinal - trocado
    if restante < 0:
        st.info(f"A troca passa do total: {formatar_moeda(-restante)} serão devolvidos ao cliente (conta a pagar).",
                icon=":material/swap_horiz:")
    pagamentos = pagamento(f"{PREFIXO_FORM}pag", FORMAS_BLOCOS, contas, restante, usuario, financeiras=financeiras,
                           max_parcelas={"cartao": 12, "parcelado": 60},
                           iniciais=[p for p in pag_atuais if p["forma"] != "troca"])
    if troca:
        pagamentos.append(troca)
    observacoes = st.text_area("Observações", (venda["observacoes"] or "") if venda else "", height=68,
                               key=f"{PREFIXO_FORM}obs")
    st.metric("Total da venda", formatar_moeda(total))

    dados = {"cliente_id": cliente, "vendedor_id": vendedor, "data_operacao": dia, "itens": itens,
             "pagamentos": pagamentos, "observacoes": observacoes}

    if venda:  # edição de orçamento aberto: salva; o fechamento é pelo "Fechar venda" da lista
        validade = st.number_input("Validade (dias) *", min_value=1, max_value=60, step=1,
                                   value=int(venda["validade_dias"]), key=f"{PREFIXO_FORM}validade")
        if st.button("Salvar orçamento", type="primary", icon=":material/save:", key=f"{PREFIXO_FORM}orcamento"):
            if executar(lambda: svc.salvar_orcamento(venda["id"], {**dados, "validade_dias": validade}, usuario),
                        "Orçamento salvo."):
                limpar_formulario()
                st.rerun()
        return

    acess_escolhidos = [{"codigo": acessorios[a["acessorio_id"]]["codigo"], "quantidade": a["quantidade"]}
                        for a in itens_acess if a["acessorio_id"]]
    efeitos = efeitos_previstos([carros[i] for i in escolhidos], acess_escolhidos, pagamentos, contas, financeiras)
    if efeitos:
        st.info("Ao fechar a venda, numa única operação:\n" + "\n".join(f"- {e}" for e in efeitos),
                icon=":material/sync_alt:")
    bloqueado = False
    if abaixo_do_custo:
        if sessao.perfil == "admin":
            bloqueado = not st.checkbox(f"Confirmo a venda abaixo do custo ({', '.join(abaixo_do_custo)})",
                                        key=f"{PREFIXO_FORM}abaixo")
        else:
            st.error(f"Preço abaixo do custo ({', '.join(abaixo_do_custo)}): só um administrador fecha esta venda "
                     "(RN-34). Dá para salvar como orçamento.", icon=":material/lock:")
            bloqueado = True
    with st.container(horizontal=True, vertical_alignment="bottom"):
        fechar = st.button("Fechar venda", type="primary", icon=":material/check:", key=f"{PREFIXO_FORM}fechar",
                           disabled=bloqueado)
        with st.popover("Salvar como orçamento", icon=":material/request_quote:"):
            st.caption("O orçamento reserva os veículos até o vencimento. Para concluir, use \"Fechar venda\" na "
                       "linha dele.")
            validade = st.number_input("Validade (dias) *", min_value=1, max_value=60, step=1, value=7,
                                       key=f"{PREFIXO_FORM}validade")
            orcamento = st.button("Salvar orçamento", icon=":material/save:", key=f"{PREFIXO_FORM}orcamento")
    resultado: dict = {}
    if fechar and executar(lambda: resultado.setdefault("id", svc.fechar(dados, usuario)), "Venda fechada."):
        limpar_formulario()
        st.session_state["vd_detalhe"] = resultado["id"]
        proximo_passo(f"Venda #{resultado['id']} fechada. O recibo está no detalhe abaixo, e o que é a prazo já está "
                      "em Contas a receber.", "contas_receber")
        st.rerun()
    if orcamento and executar(lambda: resultado.setdefault(
            "id", svc.salvar_orcamento(None, {**dados, "validade_dias": validade}, usuario)), "Orçamento salvo."):
        limpar_formulario()
        st.session_state["vd_detalhe"] = resultado["id"]
        proximo_passo(f"Orçamento #{resultado['id']} salvo: os veículos estão reservados até "
                      f"{dia + timedelta(days=int(validade)):%d/%m/%Y}. Para concluir, use \"Fechar venda\" na linha "
                      "do orçamento.")
        st.rerun()


# ---------------------------------------------------------------- ações


@st.dialog("Registrar sinal")
def dialogo_sinal(venda: dict) -> None:
    contas = {c["id"]: c["nome"] for c in svc.opcoes_formulario()["contas"]}
    st.write(f"Sinal do orçamento **#{venda['id']}** ({venda['cliente']}). Entra no caixa agora e conta no total.")
    c1, c2 = st.columns(2)
    forma = c1.selectbox("Forma *", list(svc.A_VISTA), format_func=svc.A_VISTA.get, key="vds_forma")
    conta = c2.selectbox("Conta *", list(contas), format_func=contas.get, index=0 if len(contas) == 1 else None,
                         placeholder="Selecione", key="vds_conta")
    c3, c4 = st.columns(2)
    valor = c3.number_input("Valor (R$) *", min_value=0.0, step=100.0, format="%.2f", key="vds_valor")
    dia = c4.date_input("Data", value=date.today(), min_value=venda["data_operacao"], max_value=date.today(),
                        format="DD/MM/YYYY", key="vds_data")
    if st.button("Registrar sinal", type="primary", icon=":material/payments:", key="vds_salvar"):
        dados = {"forma": forma, "valor": valor, "conta_financeira_id": conta, "data_operacao": dia}
        if executar(lambda: svc.registrar_sinal(venda["id"], dados, usuario), "Sinal registrado no caixa."):
            st.rerun()


@st.dialog("Fechar venda", width="large")
def dialogo_aprovar(detalhe: dict) -> None:
    venda = detalhe["venda"]
    st.write(f"Fechar a venda do orçamento **#{venda['id']}** para **{venda['cliente']}** "
             f"({formatar_moeda(venda['total'])})?")
    carros = [i for i in detalhe["itens"] if i["veiculo_id"]]
    if carros:
        tabela_simples([{"Veículo": f"{i['placa']} - {i['veiculo']}", "Preço": formatar_moeda(i["preco_unitario"]),
                         "Custo total": formatar_moeda(i["custo_veiculo"]), "Margem": formatar_moeda(i["margem"])}
                        for i in carros], "Margem por veículo")
    abaixo = [i["placa"] for i in carros if i["margem"] < 0]
    if abaixo:
        if sessao.perfil == "admin":
            st.warning(f"Venda abaixo do custo ({', '.join(abaixo)}). Como administrador, você pode fechar (RN-34).",
                       icon=":material/trending_down:")
        else:
            st.error(f"Venda abaixo do custo ({', '.join(abaixo)}): só um administrador pode fechar (RN-34).",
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
    if st.button("Fechar venda", type="primary", icon=":material/check:", key="vda_conf_aprovar",
                 disabled=bool(abaixo) and sessao.perfil != "admin"):
        if executar(lambda: svc.aprovar(venda["id"], usuario, dia), f"Venda #{venda['id']} fechada."):
            st.session_state["vd_detalhe"] = venda["id"]
            proximo_passo(f"Venda #{venda['id']} fechada. O recibo está no detalhe abaixo, e o que é a prazo já está "
                          "em Contas a receber.", "contas_receber")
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
st.caption("\"Nova venda\" fecha a venda num formulário só. Se o cliente ainda vai decidir, salve como orçamento: "
           "ele reserva o veículo e depois vira venda com \"Fechar venda\" na lista.")
with st.container(horizontal=True, vertical_alignment="bottom"):
    busca = st.text_input("Buscar", key="vd_busca", placeholder="Cliente, vendedor, placa, acessório")
    situacao = selecionar_opcao("Situação", {"": "Todas", **svc.SITUACOES}, st.session_state.get("vd_situacao"),
                                "vd_situacao")
    novo = st.button("Nova venda", icon=":material/point_of_sale:", type="primary", key="vd_novo")

if novo:
    limpar_formulario()
    dialogo_venda(None)

lista = svc.listar(busca, situacao or None)
if not lista:
    st.info("Nenhuma venda encontrada. Use \"Nova venda\" para começar.", icon=":material/info:")
    st.stop()

ACOES = {"orcamento": ":material/check_circle: Fechar venda"}
indice, clicada, _ = tabela_com_acoes(
    [{"Nº": v["id"], "Data": formatar_data(v["data_venda"] or v["data_operacao"]), "Cliente": v["cliente"],
      "Vendedor": v["vendedor"], "Itens": ", ".join(x for x in (v["veiculos"], v["acessorios"]) if x),
      "Total": formatar_moeda(v["total"]), "Sinal": formatar_moeda(v["sinal"]) if v["sinal"] else "",
      "Situação": svc.SITUACOES[v["situacao"]]} for v in lista],
    [ACOES.get(v["situacao"], ":material/visibility: Detalhe") for v in lista],
    "vd", "Orçamentos e vendas com cliente, itens, total e situação", selecionavel=True)
st.caption(f"{len(lista)} registro(s). \"Detalhe\" (ou marcar a linha) mostra itens, pagamentos, efeitos, recibo e "
           "as ações possíveis.")
if indice is not None:
    st.session_state["vd_detalhe"] = lista[indice]["id"]
if clicada is not None:
    st.session_state["vd_detalhe"] = lista[clicada]["id"]
    if lista[clicada]["situacao"] == "orcamento":
        dialogo_aprovar(svc.detalhe(lista[clicada]["id"]))

selecionada = next((v for v in lista if v["id"] == st.session_state.get("vd_detalhe")), None)
if selecionada:
    detalhe = svc.detalhe(selecionada["id"])
    situacao_atual = selecionada["situacao"]
    with st.container(horizontal=True):
        if situacao_atual == "orcamento":
            if st.button("Fechar venda", type="primary", icon=":material/check_circle:", key="vd_aprovar"):
                dialogo_aprovar(detalhe)
            if st.button("Registrar sinal", icon=":material/payments:", key="vd_sinal"):
                limpar_blocos("vds_")
                dialogo_sinal(selecionada)
            if st.button("Editar", icon=":material/edit:", key="vd_editar"):
                limpar_formulario()
                dialogo_venda(detalhe)
        if situacao_atual in ("orcamento", "vencido") and st.button("Recusar", icon=":material/block:",
                                                                    key="vd_recusar"):
            dialogo_recusar(selecionada)
        if situacao_atual == "aprovada":
            st.download_button("Baixar recibo", data=recibo.gerar_html(svc.recibo(selecionada["id"])),
                               file_name=f"recibo-venda-{selecionada['id']}.html", mime="text/html", type="primary",
                               icon=":material/receipt:", key="vd_recibo",
                               help="Abra no navegador e imprima (ou salve em PDF).")
            if st.button("Cancelar venda", icon=":material/undo:", key="vd_cancelar"):
                dialogo_cancelar(selecionada)
    painel(detalhe)
