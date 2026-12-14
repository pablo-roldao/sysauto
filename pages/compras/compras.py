"""Compras de veículos e de acessórios (RN-04 a 08, RN-16), registradas num formulário só e
já aprovadas. Só interface: toda regra está em services/compras.py."""

from datetime import date
from decimal import Decimal

import pandas as pd
import streamlit as st

from core.auth import usuario_atual
from pages._blocos import aplicar_pendente, itens_acessorios, limpar_blocos, novo_vendedor_particular, pagamento
from pages._blocos import debitos as debitos_blocos
from pages._formularios import formulario_veiculo
from pages._ui import (decimal_ou_zero, executar, formatar_data, formatar_moeda, mostrar_aviso, proximo_passo,
                       selecionar_opcao, tabela_com_acoes, tabela_simples)
from services import compras as svc
from services import financeiro
from services.erros import RegraNegocioError

usuario = usuario_atual().email
PREFIXO_FORM = "cpf_"  # chaves dos widgets do formulário (limpas a cada novo formulário)


# ---------------------------------------------------------------- utilidades


def limpar_formulario() -> None:
    limpar_blocos(PREFIXO_FORM, "cv_", "rv_", "_novo_cpf_", "_novo_cv_")


def efeitos_previstos(tipo: str, placa: str | None, valor_veiculo: Decimal, debitos: list[dict],
                      pagamentos: list[dict], contas: dict[int, str]) -> list[str]:
    """O que o registro vai gerar nos outros módulos (mostrado antes de confirmar)."""
    efeitos = []
    if tipo == "veiculo":
        efeitos.append(f"o veículo {placa or ''} entra no estoque com status Em preparação e custo de "
                       f"{formatar_moeda(valor_veiculo)};")
    else:
        efeitos.append("os itens entram no estoque e atualizam o custo médio;")
    for p in pagamentos:
        if p["valor"] <= 0:
            continue
        if p["forma"] == "parcelado":
            efeitos.append(f"{p.get('parcelas') or 1} conta(s) a pagar ao fornecedor somando {formatar_moeda(p['valor'])};")
        else:
            conta = contas.get(p.get("conta_financeira_id"), "a escolher")
            efeitos.append(f"saída de {formatar_moeda(p['valor'])} da conta {conta} ({svc.FORMAS[p['forma']]});")
    for d in debitos:
        if d["descontado"] and decimal_ou_zero(d["valor"]) > 0:
            efeitos.append(f"conta a pagar de {formatar_moeda(decimal_ou_zero(d['valor']))} a {d['credor'] or 'credor'} "
                           f"({svc.TIPOS_DEBITO[d['tipo']]}).")
    return efeitos


# ---------------------------------------------------------------- formulário (compra registrada já aprovada)


@st.dialog("Registrar compra", width="large")
def dialogo_formulario(tipo: str) -> None:
    st.subheader(f"Compra de {svc.TIPOS[tipo].lower()}")
    try:
        opcoes = svc.opcoes_formulario(tipo)
    except RegraNegocioError as erro:
        st.error(str(erro))
        return
    fornecedores = {f["id"]: f["nome"] for f in opcoes["fornecedores"]}
    contas = {c["id"]: c["nome"] for c in opcoes["contas"]}

    st.markdown("**1. De quem a loja está comprando**")
    chave_forn = f"{PREFIXO_FORM}fornecedor"
    aplicar_pendente(chave_forn)
    c1, c2 = st.columns([3, 1])
    lista_forn = list(fornecedores)
    fornecedor_id = c1.selectbox("Vendedor particular *" if tipo == "veiculo" else "Fornecedor de acessórios *",
                                 lista_forn, format_func=fornecedores.get, placeholder="Selecione",
                                 index=0 if len(lista_forn) == 1 else None, key=chave_forn)
    data_compra = c2.date_input("Data da compra *", value=date.today(), max_value=date.today(), format="DD/MM/YYYY",
                                key=f"{PREFIXO_FORM}data")
    if tipo == "veiculo":
        novo_vendedor_particular(usuario, chave_forn, aberto=not fornecedores)
    elif not fornecedores:
        st.warning("Cadastre antes um fornecedor do tipo Acessórios em Cadastros → Fornecedores.",
                   icon=":material/person_add:")

    dados = {"tipo": tipo, "fornecedor_id": fornecedor_id, "data_operacao": data_compra}
    placa = None
    if tipo == "veiculo":
        st.markdown("**2. Veículo**")
        fichas = {v["id"]: f"{v['placa']} - {v['marca']} {v['modelo']} {v['ano_modelo']}" for v in opcoes["fichas"]}
        origem = "Novo veículo"
        if fichas:
            origem = st.segmented_control("Ficha do veículo", ["Novo veículo", "Ficha já cadastrada"],
                                          default="Novo veículo", required=True, key=f"{PREFIXO_FORM}origem")
        if origem == "Novo veículo":
            dados["veiculo_novo"] = formulario_veiculo(None, prefixo="cv", usuario=usuario)
            placa = dados["veiculo_novo"]["placa"]
        else:
            dados["veiculo_id"] = st.selectbox("Ficha (veículo ainda fora do estoque) *", list(fichas),
                                               format_func=fichas.get, index=None, placeholder="Selecione",
                                               key=f"{PREFIXO_FORM}ficha")
            placa = fichas.get(dados["veiculo_id"], "").split(" - ")[0] or None
        st.markdown("**3. Valor e débitos**")
        dados["valor_veiculo"] = st.number_input("Valor de compra do veículo (R$) *", min_value=0.0, step=500.0,
                                                 format="%.2f", key=f"{PREFIXO_FORM}valor")
        dados["debitos"] = debitos_blocos(f"{PREFIXO_FORM}debitos", svc.TIPOS_DEBITO)
        bruto = decimal_ou_zero(dados["valor_veiculo"])
    else:
        st.markdown("**2. Itens**")
        acessorios = {a["id"]: a for a in opcoes["acessorios"]}
        if not acessorios:
            st.warning("Cadastre os acessórios antes em Estoque → Acessórios e peças.", icon=":material/build:")
        dados["itens"] = itens_acessorios(f"{PREFIXO_FORM}itens", acessorios, "custo_unitario", "Custo unitário (R$)",
                                          lambda a: None)
        dados["debitos"] = []
        bruto = sum((decimal_ou_zero(i["quantidade"]) * decimal_ou_zero(i["custo_unitario"]) for i in dados["itens"]
                     if i["acessorio_id"]), Decimal("0"))

    descontos = sum((decimal_ou_zero(d["valor"]) for d in dados["debitos"] if d["descontado"]), Decimal("0"))
    liquido = bruto - descontos
    st.markdown(f"**{4 if tipo == 'veiculo' else 3}. Pagamento**")
    if descontos:
        st.caption(f"Valor {formatar_moeda(bruto)} menos {formatar_moeda(descontos)} de débitos descontados: "
                   f"a loja paga {formatar_moeda(liquido)} ao vendedor.")
    dados["pagamentos"] = pagamento(f"{PREFIXO_FORM}pag", svc.FORMAS, contas, liquido, usuario,
                                    titulo_restante="o restante")
    dados["observacoes"] = st.text_input("Observações", key=f"{PREFIXO_FORM}obs")

    efeitos = efeitos_previstos(tipo, placa, bruto, dados["debitos"], dados["pagamentos"], contas)
    st.info("Ao registrar, numa única operação:\n" + "\n".join(f"- {e}" for e in efeitos), icon=":material/sync_alt:")
    if st.button("Registrar compra", type="primary", icon=":material/check:", key=f"{PREFIXO_FORM}salvar"):
        resultado: dict = {}
        if executar(lambda: resultado.setdefault("id", svc.registrar(dados, usuario)), "Compra registrada."):
            limpar_formulario()
            if tipo == "veiculo":
                proximo_passo(f"Compra #{resultado['id']} registrada. O veículo {placa or ''} já está no estoque, "
                              "em preparação: o próximo passo é lançar os serviços e liberá-lo para venda.",
                              "preparacao")
            else:
                proximo_passo(f"Compra #{resultado['id']} registrada. Os itens já estão no estoque.", "acessorios")
            st.rerun()


# ---------------------------------------------------------------- ações


@st.dialog("Aprovar compra antiga")
def dialogo_aprovar(detalhe: dict) -> None:
    compra = detalhe["compra"]
    st.write(f"A compra **#{compra['id']}** de **{compra['fornecedor']}** ficou em rascunho, de antes de a compra "
             "passar a ser registrada já aprovada. Aprovar gera agora a entrada no estoque e os lançamentos financeiros.")
    if st.button("Aprovar", type="primary", icon=":material/check:", key="cp_conf_aprovar"):
        if executar(lambda: svc.aprovar(compra["id"], usuario), f"Compra #{compra['id']} aprovada."):
            st.rerun()
    with st.expander("Não deve virar compra? Recusar o rascunho", icon=":material/block:"):
        st.caption("A compra fica no histórico como recusada, sem efeitos no estoque nem no financeiro.")
        motivo = st.text_input("Motivo *", key="cp_motivo_recusa")
        if st.button("Recusar rascunho", icon=":material/block:", key="cp_conf_recusar"):
            if executar(lambda: svc.recusar(compra["id"], motivo, usuario), f"Compra #{compra['id']} recusada."):
                st.rerun()


@st.dialog("Cancelar compra")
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
                tabela_simples([{"Item": f"{i['codigo']} - {i['nome']}", "Quantidade": i["quantidade"],
                         "Custo unitário": formatar_moeda(i["custo_unitario"]),
                         "Total": formatar_moeda(i["quantidade"] * i["custo_unitario"])} for i in detalhe["itens"]],
                       "Itens da compra")
            else:
                st.markdown("**Débitos**")
                tabela_simples([{"Tipo": svc.TIPOS_DEBITO[d["tipo"]], "Credor": d["credor"], "Valor": formatar_moeda(d["valor"]),
                         "Descontado": "Sim" if d["descontado"] else "Não (informativo)",
                         "Vencimento": formatar_data(d["vencimento"])} for d in detalhe["debitos"]],
                       "Débitos do veículo")
            st.markdown("**Pagamentos**")
            tabela_simples([{"Forma": svc.FORMAS[p["forma"]], "Valor": formatar_moeda(p["valor"]), "Conta": p["conta"] or "",
                     "Parcelas": p["parcelas"] or "", "1º vencimento": formatar_data(p["primeiro_vencimento"])}
                    for p in detalhe["pagamentos"]], "Pagamentos da compra")
            if compra["observacoes"]:
                st.caption(f"Observações: {compra['observacoes']}")
        with efeitos:
            if compra["status"] in ("rascunho", "recusada"):
                st.info("Compra antiga em rascunho ou recusada: não gerou efeitos.", icon=":material/info:")
            st.markdown("**Estoque (livro-razão)**")
            tabela_simples([{"Data": formatar_data(m["data_operacao"]), "Tipo": "Entrada" if m["tipo"] == "entrada" else "Saída",
                     "Item": m["placa"] or f"{m['acessorio_codigo']} - {m['acessorio_nome']}",
                     "Qtd": m["quantidade"], "Custo total": formatar_moeda(m["custo_total"]),
                     "Descrição": m["descricao"]} for m in detalhe["movimentacoes_estoque"]],
                   "Movimentações de estoque geradas pela compra")
            st.markdown("**Caixa e bancos**")
            tabela_simples([{"Data": formatar_data(m["data_operacao"]), "Conta": m["conta"],
                     "Tipo": "Entrada" if m["tipo"] == "entrada" else "Saída", "Valor": formatar_moeda(m["valor"]),
                     "Descrição": m["descricao"]} for m in detalhe["movimentacoes_financeiras"]],
                   "Movimentações financeiras geradas pela compra")
            st.markdown("**Contas a pagar**")
            tabela_simples([{"Vencimento": formatar_data(t["vencimento"]), "Favorecido": t["favorecido"],
                     "Descrição": t["descricao"], "Valor": formatar_moeda(t["valor"]),
                     "Status": financeiro.STATUS_TITULO[t["status"]]} for t in detalhe["contas_pagar"]],
                   "Contas a pagar geradas pela compra")
        with historico:
            tabela_simples([{"Quando": h["created_at"].strftime("%d/%m/%Y %H:%M"), "Data da operação": formatar_data(h["data_operacao"]),
                     "De": svc.STATUS.get(h["status_anterior"], "—"), "Para": svc.STATUS[h["status_novo"]],
                     "Motivo": h["motivo"] or "", "Usuário": h["usuario_email"]} for h in detalhe["historico"]],
                   "Histórico de status da compra")


# ---------------------------------------------------------------- página

mostrar_aviso()
st.title("Compras")
st.caption("A compra é registrada num formulário só: o veículo entra no estoque, em preparação, e o pagamento sai "
           "do caixa ou vira contas a pagar.")
with st.container(horizontal=True):
    nova_veiculo = st.button("Registrar compra de veículo", icon=":material/directions_car:", type="primary",
                             key="cp_nova_veiculo")
    nova_acessorios = st.button("Registrar compra de acessórios", icon=":material/build:", key="cp_nova_acessorios")
with st.container(horizontal=True, vertical_alignment="bottom"):
    busca = st.text_input("Buscar", key="cp_busca", placeholder="Fornecedor, placa, modelo, item")
    status = selecionar_opcao("Status", {"": "Todos", "aprovada": "Aprovada", "cancelada": "Cancelada"},
                              st.session_state.get("cp_filtro_status"), "cp_filtro_status")
    tipo = selecionar_opcao("Tipo", {"": "Todos", **svc.TIPOS}, st.session_state.get("cp_filtro_tipo"),
                            "cp_filtro_tipo")

if nova_veiculo or nova_acessorios:
    limpar_formulario()
    dialogo_formulario("veiculo" if nova_veiculo else "acessorios")

compras = svc.listar(busca, status or None, tipo or None)
if not compras:
    st.info("Nenhuma compra encontrada. Use \"Registrar compra de veículo\" para começar.", icon=":material/info:")
    st.stop()

antigas = [c for c in compras if c["status"] == "rascunho"]
if antigas:
    st.warning(f"{len(antigas)} compra(s) antiga(s) ficaram em rascunho. Clique em \"Aprovar\" na linha para "
               "concluir ou recusar.", icon=":material/pending_actions:")
selecionada_idx, clicada, _ = tabela_com_acoes(
    [{"Nº": c["id"], "Data": formatar_data(c["data_operacao"]), "Tipo": svc.TIPOS[c["tipo"]],
      "Fornecedor": c["fornecedor"],
      "Veículo / itens": f"{c['placa']} - {c['veiculo']}" if c["tipo"] == "veiculo" else (c["itens"] or ""),
      "Valor bruto": formatar_moeda(c["valor_bruto"]), "Descontos": formatar_moeda(c["descontos"]),
      "Líquido": formatar_moeda(c["valor_bruto"] - c["descontos"]), "Status": svc.STATUS[c["status"]]}
     for c in compras],
    [":material/check_circle: Aprovar" if c["status"] == "rascunho" else ":material/visibility: Detalhe"
     for c in compras],
    "cp", "Compras de veículos e acessórios", selecionavel=True)
st.caption(f"{len(compras)} compra(s). \"Detalhe\" (ou marcar a linha) mostra o que a compra gerou no estoque e no "
           "financeiro, e a opção de cancelar.")
if clicada is not None:
    if compras[clicada]["status"] == "rascunho":
        dialogo_aprovar(svc.detalhe(compras[clicada]["id"]))
    else:
        st.session_state["cp_detalhe"] = compras[clicada]["id"]
if selecionada_idx is not None:
    st.session_state["cp_detalhe"] = compras[selecionada_idx]["id"]

atual = next((c for c in compras if c["id"] == st.session_state.get("cp_detalhe")), None)
if atual:
    detalhe = svc.detalhe(atual["id"])
    if atual["status"] == "aprovada" and st.button("Cancelar compra", icon=":material/undo:", key="cp_cancelar",
                                                   help="Estorna o estoque, o caixa e as contas a pagar."):
        dialogo_cancelar(atual)
    painel_detalhe(detalhe)
