"""Partes de formulário reaproveitadas por Compras e Vendas: pagamento em blocos (cada forma
mostra só os seus campos), linhas de itens e de débitos, e cadastro rápido de vendedor,
cliente e conta sem sair do formulário. Só interface: gravar é sempre pelos services."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, timedelta
from decimal import Decimal

import streamlit as st

from pages._ui import decimal_ou_zero, executar, formatar_moeda
from services import financeiro, pessoas

A_VISTA = ("dinheiro", "pix", "transferencia")


# ---------------------------------------------------------------- linhas dinâmicas


def _linhas(chave: str, inicial: int) -> list[int]:
    """Ids estáveis das linhas de um bloco repetível (guardados na sessão)."""
    if f"{chave}_linhas" not in st.session_state:
        st.session_state[f"{chave}_linhas"] = list(range(inicial))
        st.session_state[f"{chave}_proximo"] = inicial
    return st.session_state[f"{chave}_linhas"]


def _adicionar(chave: str) -> None:
    st.session_state[f"{chave}_linhas"].append(st.session_state[f"{chave}_proximo"])
    st.session_state[f"{chave}_proximo"] += 1


def _remover(chave: str, linha: int) -> None:
    st.session_state[f"{chave}_linhas"].remove(linha)


def limpar_blocos(*prefixos: str) -> None:
    """Apaga o estado dos formulários (linhas, valores e cadastros pendentes)."""
    for k in [k for k in st.session_state if str(k).startswith(prefixos)]:
        del st.session_state[k]


# ---------------------------------------------------------------- pagamento


def _preencher(chave: str, iniciais: list[dict], contas: dict[int, str]) -> None:
    """Na primeira vez, põe os pagamentos já gravados (edição de orçamento) nos widgets."""
    for linha, p in enumerate(iniciais):
        k = f"{chave}_{linha}"
        st.session_state[f"{k}_forma"] = p["forma"]
        st.session_state[f"{k}_valor"] = float(p["valor"])
        if p.get("conta_financeira_id"):
            st.session_state[f"{k}_conta_{p['forma']}_{len(contas)}"] = p["conta_financeira_id"]
        if p.get("parcelas"):
            st.session_state[f"{k}_parcelas"] = int(p["parcelas"])
        if p.get("primeiro_vencimento"):
            st.session_state[f"{k}_vencimento" if p["forma"] != "financiamento" else f"{k}_venc_fin"] = \
                p["primeiro_vencimento"]
        if p.get("fornecedor_id"):
            st.session_state[f"{k}_financeira"] = p["fornecedor_id"]
        if p.get("percentual_retorno") is not None:
            st.session_state[f"{k}_retorno"] = float(p["percentual_retorno"])


def pagamento(chave: str, formas: dict[str, str], contas: dict[int, str], total: Decimal, usuario: str,
              financeiras: dict[int, str] | None = None, max_parcelas: dict[str, int] | None = None,
              titulo_restante: str = "o que falta", iniciais: list[dict] | None = None) -> list[dict]:
    """Uma ou mais formas de pagamento. Cada bloco mostra só os campos da forma escolhida, e o
    último recebe automaticamente o que falta para fechar `total`. Devolve as linhas no formato
    que os services validam (forma, valor, conta, parcelas, vencimento, financeira, retorno)."""
    max_parcelas = max_parcelas or {}
    iniciais = [p for p in (iniciais or []) if p["forma"] in formas]
    if f"{chave}_linhas" not in st.session_state and iniciais:
        _preencher(chave, iniciais, contas)
    linhas = _linhas(chave, max(len(iniciais), 1))
    pagamentos: list[dict] = []
    soma_anteriores = Decimal("0")
    if not contas:
        st.warning("Nenhuma conta financeira cadastrada: pagamentos à vista precisam de uma. "
                   "Cadastre abaixo ou use uma forma a prazo.", icon=":material/account_balance:")
        nova_conta(f"{chave}_nova_conta", usuario)
    if total <= 0:
        st.caption("Informe o valor acima para preencher o pagamento.")
        return []
    for posicao, linha in enumerate(linhas):
        ultimo = posicao == len(linhas) - 1
        k = f"{chave}_{linha}"
        with st.container(border=True):
            c_forma, c_valor, c_remover = st.columns([2, 2, 1], vertical_alignment="bottom")
            forma = c_forma.selectbox(f"Forma de pagamento {posicao + 1}" if len(linhas) > 1 else "Forma de pagamento",
                                      list(formas), format_func=formas.get, key=f"{k}_forma")
            if ultimo:
                valor = total - soma_anteriores
                c_valor.metric("Valor" if len(linhas) == 1 else f"Valor ({titulo_restante})", formatar_moeda(valor))
            else:
                valor = decimal_ou_zero(c_valor.number_input("Valor (R$) *", min_value=0.0, step=100.0, format="%.2f",
                                                             key=f"{k}_valor"))
                soma_anteriores += valor
            if len(linhas) > 1:
                c_remover.button("Remover", icon=":material/delete:", key=f"{k}_remover",
                                 on_click=_remover, args=(chave, linha))
            linha_pag = {"forma": forma, "valor": valor}
            linha_pag.update(_campos_da_forma(k, forma, contas, financeiras or {}, max_parcelas.get(forma, 60)))
        pagamentos.append(linha_pag)
    if pagamentos and pagamentos[-1]["valor"] <= 0:
        st.warning("Os valores informados já passam do total: ajuste-os ou remova uma forma.",
                   icon=":material/calculate:")
    st.button("Adicionar outra forma de pagamento", icon=":material/add:", key=f"{chave}_adicionar",
              on_click=_adicionar, args=(chave,))
    return pagamentos


def _padrao(chave: str, valor):
    """Valor padrão só quando a sessão ainda não tem um (evita o aviso de valor duplicado)."""
    return None if chave in st.session_state else valor


def _indice(chave: str, lista: list) -> int | None:
    """Com uma opção só, ela já vem escolhida (a menos que a sessão já tenha um valor)."""
    return 0 if len(lista) == 1 and chave not in st.session_state else None


def _campos_da_forma(k: str, forma: str, contas: dict[int, str], financeiras: dict[int, str],
                     max_parcelas: int) -> dict:
    lista_contas = list(contas)
    if forma in A_VISTA:
        conta = st.selectbox("Conta financeira *", lista_contas, format_func=contas.get,
                             index=_indice(f"{k}_conta_{forma}_{len(lista_contas)}", lista_contas),
                             placeholder="Selecione",
                             key=f"{k}_conta_{forma}_{len(lista_contas)}")  # recriado quando surge conta nova
        return {"conta_financeira_id": conta}
    if forma in ("parcelado", "cartao"):
        c1, c2 = st.columns(2)
        parcelas = c1.number_input("Parcelas *", min_value=1, max_value=max_parcelas, step=1, key=f"{k}_parcelas")
        vencimento = c2.date_input("1º vencimento *", value=_padrao(f"{k}_vencimento", date.today() + timedelta(days=30)),
                                   format="DD/MM/YYYY", key=f"{k}_vencimento")
        return {"parcelas": parcelas, "primeiro_vencimento": vencimento}
    if forma == "financiamento":
        lista = list(financeiras)
        if not lista:
            st.warning("Cadastre a financeira em Cadastros → Fornecedores (tipo Financeira).",
                       icon=":material/account_balance:")
        c1, c2, c3 = st.columns([2, 1, 1])
        financeira = c1.selectbox("Financeira *", lista, format_func=financeiras.get,
                                  index=_indice(f"{k}_financeira", lista), placeholder="Selecione",
                                  key=f"{k}_financeira")
        retorno = c2.number_input("Retorno (%)", min_value=0.0, max_value=100.0, step=0.5, format="%.2f",
                                  key=f"{k}_retorno", help="Comissão que a financeira paga à loja.")
        vencimento = c3.date_input("Financeira paga em *", value=_padrao(f"{k}_venc_fin", date.today() + timedelta(days=30)),
                                   format="DD/MM/YYYY", key=f"{k}_venc_fin")
        return {"fornecedor_id": financeira, "percentual_retorno": retorno, "primeiro_vencimento": vencimento}
    return {}


# ---------------------------------------------------------------- itens de acessórios


def itens_acessorios(chave: str, acessorios: dict[int, dict], campo_preco: str, rotulo_preco: str,
                     preco_padrao: Callable[[dict], Decimal | None], atuais: list[dict] | None = None,
                     avisar_saldo: bool = False) -> list[dict]:
    """Linhas de acessório + quantidade + preço. O preço sugerido muda com o acessório."""
    atuais = atuais or []
    linhas = _linhas(chave, len(atuais))
    resultado = []
    lista = list(acessorios)
    for posicao, linha in enumerate(linhas):
        k = f"{chave}_{linha}"
        atual = atuais[linha] if linha < len(atuais) else {}
        c1, c2, c3, c4 = st.columns([4, 1, 2, 1], vertical_alignment="bottom")
        escolhido = c1.selectbox(f"Acessório {posicao + 1}", lista, placeholder="Selecione",
                                 format_func=lambda i: f"{acessorios[i]['codigo']} - {acessorios[i]['nome']}",
                                 index=lista.index(atual["acessorio_id"]) if atual.get("acessorio_id") in lista
                                 else None, key=f"{k}_acessorio")
        quantidade = c2.number_input("Qtd", min_value=1, step=1, value=int(atual.get("quantidade") or 1),
                                     key=f"{k}_qtd")
        sugerido = atual.get(campo_preco) or (preco_padrao(acessorios[escolhido]) if escolhido else None) or 0
        preco = c3.number_input(rotulo_preco, min_value=0.0, step=10.0, format="%.2f", value=float(sugerido),
                                key=f"{k}_preco_{escolhido}")  # a chave muda com o acessório: o preço sugerido acompanha
        c4.button("Remover", icon=":material/delete:", key=f"{k}_remover", on_click=_remover, args=(chave, linha))
        if escolhido and avisar_saldo and acessorios[escolhido]["saldo"] < quantidade:
            st.warning(f"{acessorios[escolhido]['codigo']}: saldo atual {acessorios[escolhido]['saldo']}.",
                       icon=":material/inventory_2:")
        resultado.append({"acessorio_id": escolhido, "quantidade": quantidade, campo_preco: preco})
    st.button("Adicionar acessório", icon=":material/add:", key=f"{chave}_adicionar", on_click=_adicionar,
              args=(chave,), disabled=not acessorios)
    return resultado


# ---------------------------------------------------------------- débitos do veículo (compra)


def debitos(chave: str, tipos: dict[str, str]) -> list[dict]:
    if not st.toggle("O veículo tem débitos (IPVA, multa, gravame...)?", key=f"{chave}_tem"):
        return []
    linhas = _linhas(chave, 1)
    resultado = []
    for posicao, linha in enumerate(linhas):
        k = f"{chave}_{linha}"
        with st.container(border=True):
            c1, c2, c3 = st.columns([2, 3, 2])
            tipo = c1.selectbox(f"Débito {posicao + 1}", list(tipos), format_func=tipos.get, key=f"{k}_tipo")
            credor = c2.text_input("Credor *", key=f"{k}_credor", placeholder="DETRAN-PE, banco do gravame...")
            valor = c3.number_input("Valor (R$) *", min_value=0.0, step=50.0, format="%.2f", key=f"{k}_valor")
            c4, c5, c6 = st.columns([3, 2, 1], vertical_alignment="bottom")
            descontado = c4.checkbox("Descontar do valor pago ao vendedor (vira conta a pagar)", value=True,
                                     key=f"{k}_descontado")
            vencimento = c5.date_input("Vencimento", value=None, format="DD/MM/YYYY", key=f"{k}_vencimento")
            c6.button("Remover", icon=":material/delete:", key=f"{k}_remover", on_click=_remover, args=(chave, linha))
        resultado.append({"tipo": tipo, "credor": credor, "valor": valor, "descontado": descontado,
                          "vencimento": vencimento})
    st.button("Adicionar débito", icon=":material/add:", key=f"{chave}_adicionar", on_click=_adicionar, args=(chave,))
    return resultado


# ---------------------------------------------------------------- cadastro rápido


def aplicar_pendente(chave_select: str) -> None:
    """Depois de um cadastro rápido, deixa o registro novo escolhido no selectbox. Chamar antes
    de desenhar o selectbox (o valor de um widget só pode ser definido antes dele existir)."""
    novo = st.session_state.pop(f"_novo_{chave_select}", None)
    if novo is not None:
        st.session_state[chave_select] = novo


def _cadastro(rotulo: str, chave: str, chave_select: str | None, campos: Callable[[], dict],
              criar: Callable[[dict], int], aberto: bool) -> None:
    with st.expander(rotulo, icon=":material/person_add:", expanded=aberto):
        dados = campos()
        if st.button("Cadastrar", icon=":material/check:", key=f"{chave}_cadastrar"):
            resultado: dict = {}
            if executar(lambda: resultado.setdefault("id", criar(dados)), "Cadastrado."):
                if chave_select:
                    st.session_state[f"_novo_{chave_select}"] = resultado["id"]
                limpar_blocos(f"{chave}_")
                st.rerun(scope="fragment")


def novo_vendedor_particular(usuario: str, chave_select: str, aberto: bool = False) -> None:
    def campos() -> dict:
        c1, c2 = st.columns([3, 2])
        return {"tipo": "vendedor_particular", "tipo_pessoa": "PF",
                "nome": c1.text_input("Nome do vendedor *", key="rv_nome"),
                "documento": c2.text_input("CPF *", key="rv_cpf", placeholder="000.000.000-00"),
                "telefone": st.text_input("Telefone", key="rv_tel")}

    _cadastro("O vendedor não está na lista? Cadastrar agora", "rv", chave_select, campos,
              lambda d: pessoas.criar("fornecedores", d, usuario), aberto)


def novo_cliente(usuario: str, chave_select: str, aberto: bool = False) -> None:
    def campos() -> dict:
        tipo = st.segmented_control("Tipo de cliente", ["PF", "PJ"], default="PF", required=True, key="rc_tipo",
                                    format_func={"PF": "Pessoa física", "PJ": "Pessoa jurídica"}.get)
        c1, c2 = st.columns([3, 2])
        return {"tipo_pessoa": tipo, "nome": c1.text_input("Nome do cliente *", key="rc_nome"),
                "documento": c2.text_input("CPF *" if tipo == "PF" else "CNPJ *", key="rc_doc"),
                "telefone": st.text_input("Telefone", key="rc_tel")}

    _cadastro("O cliente não está na lista? Cadastrar agora", "rc", chave_select, campos,
              lambda d: pessoas.criar("clientes", d, usuario), aberto)


def nova_conta(chave: str, usuario: str) -> None:
    def campos() -> dict:
        c1, c2 = st.columns([3, 2])
        return {"nome": c1.text_input("Nome da conta *", key=f"{chave}_nome", placeholder="Caixa da loja, Banco..."),
                "tipo": c2.selectbox("Tipo", ["caixa", "banco"], format_func={"caixa": "Caixa", "banco": "Banco"}.get,
                                     key=f"{chave}_tipo")}

    _cadastro("Cadastrar conta financeira", chave, None, campos,
              lambda d: financeiro.criar_conta(d, usuario), True)


def novo_vendedor_loja(usuario: str, chave_select: str, aberto: bool = False) -> None:
    def campos() -> dict:
        c1, c2 = st.columns([3, 2])
        return {"nome": c1.text_input("Nome do vendedor *", key="rl_nome"),
                "cpf": c2.text_input("CPF *", key="rl_cpf", placeholder="000.000.000-00")}

    _cadastro("O vendedor da loja não está na lista? Cadastrar agora", "rl", chave_select, campos,
              lambda d: pessoas.criar("vendedores", d, usuario), aberto)
