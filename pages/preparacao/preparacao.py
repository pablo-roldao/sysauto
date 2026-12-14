"""Preparação dos veículos para venda (RN-09 a 14): serviços e peças, em passos guiados até
a liberação para venda. Só interface: as regras estão em services/preparacao.py."""

from datetime import date

import pandas as pd
import streamlit as st

from core.auth import usuario_atual
from pages._ui import (executar, formatar_data, formatar_moeda, mostrar_aviso, proximo_passo, tabela_com_acoes,
                       tabela_simples)
from services import financeiro, veiculos
from services import preparacao as svc
from services.permissoes import pode_editar

sessao = usuario_atual()
usuario = sessao.email
edita = pode_editar(sessao.perfil, "preparacao")
FILTROS = {"em_preparacao": "Em preparação", "disponivel": "Disponível"}


# ---------------------------------------------------------------- diálogos


def limpar(prefixo: str) -> None:
    """Widgets de diálogo guardam valor entre aberturas: limpa antes de abrir de novo."""
    for chave in [k for k in st.session_state if str(k).startswith(prefixo)]:
        del st.session_state[chave]


@st.dialog("Serviço de preparação")
def dialogo_servico(veiculo: dict, servico: dict | None) -> None:
    st.caption(f"{veiculo['marca']} {veiculo['modelo']} · {veiculo['placa']}")
    prestadores = {p["id"]: f"{p['nome']} ({p['tipo']})" for p in svc.opcoes()["prestadores"]}
    s = servico or {}
    c1, c2 = st.columns(2)
    categorias = list(svc.CATEGORIAS)
    categoria = c1.selectbox("Categoria *", categorias, format_func=svc.CATEGORIAS.get, key="srv_categoria",
                             index=categorias.index(s["categoria"]) if s else 0)
    valor = c2.number_input("Valor (R$)", min_value=0.0, step=50.0, format="%.2f", key="srv_valor",
                            value=float(s.get("valor") or 0))
    descricao = st.text_input("Descrição *", s.get("descricao") or "", key="srv_descricao")
    lista = list(prestadores)
    prestador = st.selectbox("Prestador", lista, format_func=prestadores.get, placeholder="Equipe própria",
                             index=lista.index(s["fornecedor_id"]) if s.get("fornecedor_id") in lista else None,
                             key="srv_prestador",
                             help="Sem prestador = equipe própria. Com prestador e valor, concluir gera conta a pagar.")
    if not prestadores:
        st.caption("Para serviço de terceiro, cadastre a oficina em Cadastros → Fornecedores (tipo Prestador de "
                   "serviço). Sem prestador, o serviço é da equipe própria.")
    ja_feito = False
    if not servico:
        ja_feito = st.toggle("Serviço já feito (registrar como concluído)", key="srv_ja_feito",
                             help="Registra o serviço já concluído: entra no custo do veículo e, com prestador e "
                                  "valor, gera a conta a pagar.")
    c3, c4 = st.columns(2)
    vencimento = c3.date_input("Vencimento da conta a pagar", value=s.get("vencimento"), format="DD/MM/YYYY",
                               key="srv_vencimento", help="Se vazio, vence na data da conclusão.")
    dia = c4.date_input("Data do serviço" if ja_feito else "Data do registro",
                        value=s.get("data_operacao") or date.today(), max_value=date.today(),
                        format="DD/MM/YYYY", key="srv_data", disabled=bool(servico))
    if ja_feito and prestador and valor > 0:
        st.info(f"Gera uma conta a pagar de {formatar_moeda(valor)} a {prestadores[prestador].rsplit(' (', 1)[0]}.",
                icon=":material/receipt_long:")
    rotulo = "Registrar serviço concluído" if ja_feito else "Salvar"
    if st.button(rotulo, type="primary", icon=":material/save:", key="srv_salvar"):
        dados = {"veiculo_id": veiculo["id"], "categoria": categoria, "descricao": descricao, "valor": valor,
                 "fornecedor_id": prestador, "vencimento": vencimento, "data_operacao": dia, "ja_concluido": ja_feito}
        if executar(lambda: svc.salvar_servico(servico["id"] if servico else None, dados, usuario),
                    "Serviço concluído." if ja_feito else "Serviço salvo."):
            st.rerun()


@st.dialog("Concluir serviço")
def dialogo_concluir(servico: dict) -> None:
    st.write(f"Concluir **{servico['descricao']}** ({formatar_moeda(servico['valor'])})?")
    if servico["prestador"] and servico["valor"] > 0:
        st.info(f"Gera uma conta a pagar de {formatar_moeda(servico['valor'])} a {servico['prestador']}.",
                icon=":material/receipt_long:")
    c1, c2 = st.columns(2)
    dia = c1.date_input("Data da conclusão", value=date.today(), min_value=servico["data_operacao"],
                        max_value=date.today(), format="DD/MM/YYYY", key="srv_data_conclusao")
    vencimento = c2.date_input("Vencimento", value=servico["vencimento"] or date.today(), format="DD/MM/YYYY",
                               key="srv_venc_conclusao", disabled=not (servico["prestador"] and servico["valor"] > 0))
    if st.button("Concluir", type="primary", icon=":material/task_alt:", key="srv_conf_concluir"):
        if executar(lambda: svc.concluir(servico["id"], usuario, dia, vencimento), "Serviço concluído."):
            st.rerun()


@st.dialog("Cancelar serviço")
def dialogo_cancelar_servico(servico: dict) -> None:
    st.write(f"Cancelar **{servico['descricao']}**? Ele fica no histórico e não soma no custo.")
    motivo = st.text_input("Motivo *", key="srv_motivo_cancel")
    if st.button("Cancelar serviço", type="primary", icon=":material/block:", key="srv_conf_cancelar"):
        if executar(lambda: svc.cancelar_servico(servico["id"], motivo, usuario), "Serviço cancelado."):
            st.rerun()


@st.dialog("Usar peça do estoque")
def dialogo_peca(veiculo: dict) -> None:
    acessorios = {a["id"]: a for a in svc.opcoes()["acessorios"]}
    if not acessorios:
        st.warning("Não há acessório com saldo em estoque.", icon=":material/inventory_2:")
        return
    lista = list(acessorios)
    escolhido = st.selectbox(
        "Peça ou acessório *", lista, placeholder="Selecione", index=None, key="pec_acessorio",
        format_func=lambda i: (f"{acessorios[i]['codigo']} - {acessorios[i]['nome']} (saldo {acessorios[i]['saldo']}, "
                               f"custo médio {formatar_moeda(acessorios[i]['custo_medio'])})"))
    c1, c2 = st.columns(2)
    quantidade = c1.number_input("Quantidade *", min_value=1, step=1, key="pec_qtd")
    dia = c2.date_input("Data", value=date.today(), max_value=date.today(), format="DD/MM/YYYY", key="pec_data")
    if escolhido:
        st.caption(f"Custo estimado: {formatar_moeda((acessorios[escolhido]['custo_medio'] or 0) * quantidade)} "
                   "(custo médio do momento), somado ao custo do veículo.")
    if st.button("Usar no veículo", type="primary", icon=":material/build:", key="pec_salvar"):
        if executar(lambda: svc.usar_peca(veiculo["id"], escolhido, quantidade, usuario, dia), "Peça aplicada."):
            st.rerun()


@st.dialog("Devolver peça ao estoque")
def dialogo_devolver(peca: dict) -> None:
    st.write(f"Devolver **{peca['quantidade']}x {peca['codigo']} - {peca['nome']}** ao estoque? A saída é "
             "estornada e o custo sai do veículo.")
    motivo = st.text_input("Motivo *", key="pec_motivo")
    if st.button("Devolver", type="primary", icon=":material/undo:", key="pec_conf_devolver"):
        if executar(lambda: svc.devolver_peca(peca["id"], motivo, usuario), "Peça devolvida ao estoque."):
            st.rerun()


@st.dialog("Voltar para preparação")
def dialogo_voltar(veiculo: dict) -> None:
    st.write(f"O veículo **{veiculo['placa']}** sai de Disponível e volta a receber serviços.")
    motivo = st.text_input("Motivo *", key="prep_motivo_voltar")
    if st.button("Voltar para preparação", type="primary", icon=":material/car_repair:", key="prep_conf_voltar"):
        if executar(lambda: svc.voltar_para_preparacao(veiculo["id"], motivo, usuario),
                    f"{veiculo['placa']} voltou para a preparação."):
            st.rerun()


# ---------------------------------------------------------------- detalhe do veículo


def liberar(veiculo: dict) -> None:
    if executar(lambda: svc.liberar_para_venda(veiculo["id"], usuario), f"{veiculo['placa']} liberado para venda."):
        proximo_passo(f"{veiculo['placa']} liberado: já aparece como disponível em Vendas.", "vendas")
        st.rerun()


def passos(veiculo: dict, servicos: list[dict]) -> None:
    """1. lançar serviços e peças → 2. concluir os serviços → 3. liberar para venda."""
    abertos = veiculo["servicos_abertos"]
    atual = 2 if abertos else 3
    textos = ["Lance serviços e peças", "Conclua os serviços", "Libere para venda"]
    with st.container(horizontal=True, vertical_alignment="center"):
        for n, texto in enumerate(textos, start=1):
            if n < atual:
                st.badge(f"{n}. {texto}", icon=":material/check:", color="green")
            elif n == atual:
                st.badge(f"{n}. {texto}", icon=":material/arrow_forward:", color="blue")
            else:
                st.badge(f"{n}. {texto}", color="gray")
    if abertos:
        st.caption(f"{abertos} serviço(s) em aberto: use \"Iniciar\" e \"Concluir\" na linha de cada um (ou cancele). "
                   "Depois, libere o veículo.")
    elif not servicos:
        st.caption("Sem serviço lançado. Se o carro não precisa de nada, já pode liberar para venda.")
    else:
        st.caption("Serviços concluídos: o veículo está pronto para liberar.")


def painel(veiculo: dict) -> None:
    dados = svc.detalhe(veiculo["id"])
    servicos, pecas = dados["servicos"], dados["pecas"]
    em_preparacao = veiculo["status"] == "em_preparacao"
    with st.container(border=True):
        st.subheader(f"{veiculo['marca']} {veiculo['modelo']} {veiculo['ano_modelo']} · {veiculo['placa']}")
        if em_preparacao:
            passos(veiculo, servicos)
        with st.container(horizontal=True):
            st.metric("Aquisição", formatar_moeda(veiculo["custo_aquisicao"]), border=True)
            st.metric("Serviços concluídos", formatar_moeda(veiculo["custo_servicos"]), border=True)
            st.metric("Peças", formatar_moeda(veiculo["custo_pecas"]), border=True)
            st.metric("Custo total", formatar_moeda(veiculo["custo_acumulado"]), border=True)
            st.metric("Preço anunciado", formatar_moeda(veiculo["preco_venda"]), border=True)

        if edita:
            with st.container(horizontal=True):
                if em_preparacao:
                    abertos = veiculo["servicos_abertos"]
                    if st.button("Liberar para venda", icon=":material/sell:", type="primary", key="prep_liberar",
                                 disabled=abertos > 0,
                                 help=f"Há {abertos} serviço(s) a fazer ou em andamento." if abertos else None):
                        liberar(veiculo)
                    if st.button("Novo serviço", icon=":material/add:", key="prep_novo_servico"):
                        limpar("srv_")
                        dialogo_servico(veiculo, None)
                    if st.button("Usar peça", icon=":material/build:", key="prep_usar_peca"):
                        limpar("pec_")
                        dialogo_peca(veiculo)
                elif st.button("Voltar para preparação", icon=":material/car_repair:", key="prep_voltar"):
                    dialogo_voltar(veiculo)

        aba_servicos, aba_pecas, aba_historico = st.tabs(["Serviços", "Peças", "Histórico"])
        with aba_servicos:
            if not servicos:
                st.caption("Nenhum serviço registrado.")
            else:
                acao_linha = {"a_fazer": ":material/play_arrow: Iniciar", "em_andamento": ":material/task_alt: Concluir"}
                indice, clicado, _ = tabela_com_acoes(
                    [{"Data": formatar_data(s["data_operacao"]), "Categoria": svc.CATEGORIAS[s["categoria"]],
                      "Descrição": s["descricao"], "Prestador": s["prestador"] or "Equipe própria",
                      "Valor": formatar_moeda(s["valor"]), "Status": svc.STATUS[s["status"]]} for s in servicos],
                    [acao_linha.get(s["status"]) if edita and em_preparacao else None for s in servicos],
                    "prep_servicos", "Serviços de preparação do veículo", selecionavel=True)
                if clicado is not None:
                    servico = servicos[clicado]
                    if servico["status"] == "a_fazer":
                        if executar(lambda: svc.iniciar(servico["id"], usuario), "Serviço iniciado."):
                            st.rerun()
                    elif servico["status"] == "em_andamento":
                        dialogo_concluir(servico)
                escolhido = servicos[indice] if indice is not None else None
                if edita and escolhido and escolhido["status"] in svc.ABERTOS:
                    with st.container(horizontal=True):
                        if st.button("Editar", icon=":material/edit:", key="prep_editar_servico"):
                            limpar("srv_")
                            dialogo_servico(veiculo, escolhido)
                        if st.button("Cancelar serviço", icon=":material/block:", key="prep_cancelar_servico"):
                            dialogo_cancelar_servico(escolhido)
                elif edita and any(s["status"] in svc.ABERTOS for s in servicos):
                    st.caption("Marque a linha de um serviço em aberto para editar ou cancelar.")
            if dados["contas_pagar"]:
                st.markdown("**Contas a pagar geradas**")
                tabela_simples([{"Vencimento": formatar_data(t["vencimento"]), "Favorecido": t["favorecido"],
                                 "Valor": formatar_moeda(t["valor"]), "Status": financeiro.STATUS_TITULO[t["status"]]}
                                for t in dados["contas_pagar"]], "Contas a pagar geradas pelos serviços")
        with aba_pecas:
            if not pecas:
                st.caption("Nenhuma peça aplicada.")
            else:
                evento = st.dataframe(pd.DataFrame([{
                    "Data": formatar_data(p["data_operacao"]), "Peça": f"{p['codigo']} - {p['nome']}",
                    "Qtd": p["quantidade"], "Custo unitário": formatar_moeda(p["custo_unitario"]),
                    "Custo total": formatar_moeda(p["custo_total"]), "Situação": "Devolvida" if p["devolvida"] else "Aplicada",
                } for p in pecas]), hide_index=True, on_select="rerun", selection_mode="single-row",
                    key="prep_tabela_pecas", alt="Peças do estoque aplicadas no veículo")
                linhas = evento.selection.rows
                escolhida = pecas[linhas[0]] if linhas and linhas[0] < len(pecas) else None
                if edita and escolhida and st.button("Devolver ao estoque", icon=":material/undo:", key="prep_devolver_peca",
                                                     disabled=escolhida["devolvida"] or not em_preparacao):
                    dialogo_devolver(escolhida)
        with aba_historico:
            st.markdown("**Veículo**")
            tabela_simples([{"Data": formatar_data(h["data_operacao"]), "De": veiculos.STATUS.get(h["status_anterior"], "—"),
                             "Para": veiculos.STATUS[h["status_novo"]], "Motivo": h["motivo"] or "",
                             "Usuário": h["usuario_email"]} for h in dados["historico_veiculo"]],
                           "Histórico de status do veículo")
            st.markdown("**Serviços**")
            tabela_simples([{"Data": formatar_data(h["data_operacao"]), "Serviço": h["descricao"],
                             "De": svc.STATUS.get(h["status_anterior"], "—"), "Para": svc.STATUS[h["status_novo"]],
                             "Motivo": h["motivo"] or "", "Usuário": h["usuario_email"]}
                            for h in dados["historico_servicos"]], "Histórico de status dos serviços")


# ---------------------------------------------------------------- página

mostrar_aviso()
st.title("Preparação")
st.caption("Todo carro comprado (ou recebido na troca) chega aqui. Lance os serviços e as peças, conclua os serviços "
           "e libere para venda.")
with st.container(horizontal=True, vertical_alignment="bottom"):
    situacao = st.segmented_control("Situação", list(FILTROS), format_func=FILTROS.get, default="em_preparacao",
                                    required=True, key="prep_filtro")
    busca = st.text_input("Buscar", key="prep_busca", placeholder="Placa, marca ou modelo")

lista = svc.veiculos(situacao, busca)
if not lista:
    st.info("Nenhum veículo nesta situação. Compras registradas e trocas entram aqui como 'Em preparação'.",
            icon=":material/info:")
    st.stop()


def pronto(v: dict) -> str:
    if v["status"] != "em_preparacao":
        return "Liberado"
    return "Sim" if not v["servicos_abertos"] else f"Não ({v['servicos_abertos']} serviço(s) em aberto)"


def acao(v: dict) -> str:
    if edita and v["status"] == "em_preparacao" and not v["servicos_abertos"]:
        return ":material/sell: Liberar para venda"
    return ":material/visibility: Abrir"


indice, clicada, _ = tabela_com_acoes(
    [{"Placa": v["placa"], "Veículo": f"{v['marca']} {v['modelo']} {v['ano_modelo']}",
      "Pronto para venda": pronto(v), "Dias em estoque": v["dias_em_estoque"],
      "Aquisição": formatar_moeda(v["custo_aquisicao"]), "Serviços": formatar_moeda(v["custo_servicos"]),
      "Peças": formatar_moeda(v["custo_pecas"]), "Custo total": formatar_moeda(v["custo_acumulado"]),
      "Serviços abertos": v["servicos_abertos"]} for v in lista],
    [acao(v) for v in lista], "prep", "Veículos em preparação com custos e serviços abertos", selecionavel=True)
st.caption(f"{len(lista)} veículo(s). \"Abrir\" (ou marcar a linha) mostra os passos, serviços e peças do veículo.")
if clicada is not None:
    if acao(lista[clicada]).endswith("Liberar para venda"):
        liberar(lista[clicada])
    st.session_state["prep_detalhe"] = lista[clicada]["id"]
if indice is not None:
    st.session_state["prep_detalhe"] = lista[indice]["id"]
atual = next((v for v in lista if v["id"] == st.session_state.get("prep_detalhe")), None)
if atual is None and len(lista) == 1:
    atual = lista[0]  # um carro só: já abre o painel dele
if atual:
    painel(atual)
