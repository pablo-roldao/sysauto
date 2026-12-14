"""Compras de veículos e de acessórios (RN-04 a 08, RN-15, RN-16).

A compra é registrada já aprovada: numa única transação, gera os efeitos em Estoque
(entrada no livro-razão, veículo em_preparacao) e no Financeiro (saída de caixa ou
contas a pagar, débitos descontados). O cancelamento nunca apaga: gera estornos.
Os status rascunho e recusada só existem em compras antigas."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import psycopg

from core.db import transacao
from repositories import cadastros
from repositories import compras as repo
from repositories import estoque as repo_estoque
from repositories import financeiro as repo_financeiro
from repositories import veiculos as repo_veiculos
from services import estoque, financeiro, preparacao, veiculos
from services.recibo import moeda
from services import validacoes as v
from services._comum import data_operacao, erros_do_banco, exigir_usuario
from services._comum import data_opcional as _data
from services._comum import inteiro as _inteiro
from services._comum import linha_vazia as _vazia
from services.erros import RegraNegocioError

TIPOS = {"veiculo": "Veículo", "acessorios": "Acessórios"}
STATUS = {"rascunho": "Rascunho", "aprovada": "Aprovada", "recusada": "Recusada", "cancelada": "Cancelada"}
FORMAS = {"dinheiro": "Dinheiro", "pix": "PIX", "transferencia": "Transferência", "parcelado": "Parcelado"}
TIPOS_DEBITO = {"gravame": "Gravame (financiamento)", "ipva": "IPVA", "multa": "Multa",
                "licenciamento": "Licenciamento", "outro": "Outro"}
FORNECEDOR_POR_TIPO = {"veiculo": "vendedor_particular", "acessorios": "acessorios"}
ORIGEM_ESTOQUE = {"veiculo": "compra_veiculo", "acessorios": "compra_acessorio"}
ORIGEM_PAGAR = {"veiculo": "compra_veiculo", "acessorios": "compra_acessorio"}


# ---------------------------------------------------------------- validação das linhas


def validar_pagamentos(linhas: list[dict]) -> list[dict]:
    limpos = []
    for n, linha in enumerate([l for l in linhas if not _vazia(l)], start=1):
        forma = v.opcao(linha.get("forma"), FORMAS, f"Forma do pagamento {n}")
        valor = v.dinheiro(linha.get("valor"))
        if valor <= 0:
            raise RegraNegocioError(f"Valor do pagamento {n} deve ser maior que zero.")
        if forma == "parcelado":
            vencimento = _data(linha.get("primeiro_vencimento"), f"Primeiro vencimento do pagamento {n}")
            if vencimento is None:
                raise RegraNegocioError(f"Informe o primeiro vencimento do pagamento {n} (parcelado).")
            limpos.append({"forma": forma, "valor": valor, "conta_financeira_id": None,
                           "parcelas": _inteiro(linha.get("parcelas"), f"Parcelas do pagamento {n}"),
                           "primeiro_vencimento": vencimento})
        else:
            if not linha.get("conta_financeira_id"):
                raise RegraNegocioError(f"Escolha a conta financeira do pagamento {n} ({FORMAS[forma]}).")
            limpos.append({"forma": forma, "valor": valor, "conta_financeira_id": int(linha["conta_financeira_id"]),
                           "parcelas": None, "primeiro_vencimento": None})
    return limpos


def validar_debitos(linhas: list[dict]) -> list[dict]:
    limpos = []
    for n, linha in enumerate([l for l in linhas if not _vazia(l)], start=1):
        valor = v.dinheiro(linha.get("valor"))
        if valor <= 0:
            raise RegraNegocioError(f"Valor do débito {n} deve ser maior que zero.")
        limpos.append({
            "tipo": v.opcao(linha.get("tipo"), TIPOS_DEBITO, f"Tipo do débito {n}"),
            "descricao": v.texto_opcional(linha.get("descricao")),
            "credor": v.texto_obrigatorio(linha.get("credor"), f"Credor do débito {n}"),
            "valor": valor,
            "descontado": bool(linha.get("descontado")),
            "vencimento": _data(linha.get("vencimento"), f"Vencimento do débito {n}"),
        })
    return limpos


def validar_itens(linhas: list[dict]) -> list[dict]:
    limpos = []
    for n, linha in enumerate([l for l in linhas if not _vazia(l)], start=1):
        if not linha.get("acessorio_id"):
            raise RegraNegocioError(f"Escolha o acessório do item {n}.")
        custo = v.dinheiro(linha.get("custo_unitario"))
        if custo <= 0:
            raise RegraNegocioError(f"Custo unitário do item {n} deve ser maior que zero.")
        limpos.append({"acessorio_id": int(linha["acessorio_id"]),
                       "quantidade": _inteiro(linha.get("quantidade"), f"Quantidade do item {n}"),
                       "custo_unitario": custo})
    return limpos


def resumo_valores(valor_bruto: Decimal, debitos: list[dict], pagamentos: list[dict]) -> dict:
    """Conta usada na tela (ao vivo) e na aprovação: líquido = bruto − débitos descontados."""
    descontos = sum((d["valor"] for d in debitos if d["descontado"]), Decimal("0"))
    pago = sum((p["valor"] for p in pagamentos), Decimal("0"))
    liquido = valor_bruto - descontos
    return {"bruto": valor_bruto, "descontos": descontos, "liquido": liquido, "pago": pago,
            "falta": liquido - pago}


# ---------------------------------------------------------------- consultas


def listar(busca: str | None = None, status: str | None = None, tipo: str | None = None) -> list[dict]:
    with transacao() as conn:
        return repo.listar(conn, busca, status, tipo)


def detalhe(id_: int) -> dict:
    """Compra com linhas, histórico e tudo o que ela gerou nos outros módulos."""
    with transacao() as conn:
        compra = repo.obter(conn, id_)
        if compra is None:
            raise RegraNegocioError("Compra não encontrada.")
        origem_estoque = ORIGEM_ESTOQUE[compra["tipo"]]
        documentos = [(ORIGEM_PAGAR[compra["tipo"]], id_), ("debito_veiculo", id_)]
        return {
            "compra": compra,
            "itens": repo.itens(conn, id_),
            "pagamentos": repo.pagamentos(conn, id_),
            "debitos": repo.debitos(conn, id_),
            "historico": repo.historico(conn, id_),
            "movimentacoes_estoque": repo_estoque.do_documento(conn, origem_estoque, id_),
            "movimentacoes_financeiras": repo_financeiro.movimentacoes_do_documento(conn, "compra", id_),
            "contas_pagar": repo_financeiro.contas_pagar_dos_documentos(conn, documentos),
        }


# ---------------------------------------------------------------- registro


def _exigir_fornecedor(conn: psycopg.Connection, fornecedor_id, tipo: str) -> dict:
    if not fornecedor_id:
        raise RegraNegocioError("Escolha o fornecedor.")
    fornecedor = cadastros.obter(conn, "fornecedores", int(fornecedor_id))
    esperado = FORNECEDOR_POR_TIPO[tipo]
    if fornecedor is None or not fornecedor["ativo"] or fornecedor["tipo"] != esperado:
        rotulo = "vendedor particular" if tipo == "veiculo" else "fornecedor de acessórios"
        raise RegraNegocioError(f"Escolha um {rotulo} ativo.")
    return fornecedor


def _exigir_ficha_cadastrada(conn: psycopg.Connection, veiculo_id: int) -> dict:
    veiculo = repo_veiculos.travar(conn, veiculo_id)
    if veiculo is None or not veiculo["ativo"] or veiculo["status"] != "cadastrado":
        raise RegraNegocioError("Escolha um veículo ativo com status 'Cadastrado' (ainda fora do estoque).")
    return veiculo


def _validar(dados: dict) -> dict:
    """Validação sem banco: erro de preenchimento aparece antes de abrir a transação."""
    tipo = v.opcao(dados.get("tipo"), TIPOS, "Tipo de compra")
    validos = {"tipo": tipo, "dia": data_operacao(dados.get("data_operacao")),
               "pagamentos": validar_pagamentos(dados.get("pagamentos") or []),
               "valor_veiculo": None, "debitos": [], "itens": []}
    if tipo == "veiculo":
        validos["valor_veiculo"] = v.preco(dados.get("valor_veiculo"))
        validos["debitos"] = validar_debitos(dados.get("debitos") or [])
        if not dados.get("veiculo_novo") and not dados.get("veiculo_id"):
            raise RegraNegocioError("Escolha o veículo ou cadastre um novo.")
        if dados.get("veiculo_novo"):
            veiculos.validar(dados["veiculo_novo"])
    else:
        validos["itens"] = validar_itens(dados.get("itens") or [])
        if not validos["itens"]:
            raise RegraNegocioError("Inclua pelo menos um item.")
    if not validos["pagamentos"]:
        raise RegraNegocioError("Informe a forma de pagamento.")
    return validos


def registrar(dados: dict, usuario_email: str) -> int:
    """Registra a compra já aprovada (RN-04 e RN-07), numa única transação: ficha nova do
    veículo (se for o caso), compra, entrada no estoque, caixa ou contas a pagar e débitos.
    Para veículo, `veiculo_id` aponta uma ficha 'cadastrado' ou `veiculo_novo` traz a ficha."""
    usuario = exigir_usuario(usuario_email)
    validos = _validar(dados)
    tipo, dia = validos["tipo"], validos["dia"]
    with erros_do_banco(), transacao() as conn:
        _exigir_fornecedor(conn, dados.get("fornecedor_id"), tipo)
        veiculo_id = None
        if tipo == "veiculo":
            if dados.get("veiculo_novo"):
                veiculo_id = veiculos._criar(conn, dados["veiculo_novo"], usuario, "Cadastro na compra")
            else:
                veiculo_id = int(dados["veiculo_id"])
                _exigir_ficha_cadastrada(conn, veiculo_id)
        for item in validos["itens"]:
            acessorio = cadastros.obter(conn, "acessorios", item["acessorio_id"])
            if acessorio is None or not acessorio["ativo"]:
                raise RegraNegocioError("Os itens precisam ser acessórios ativos.")

        id_ = repo.inserir(conn, {"tipo": tipo, "fornecedor_id": int(dados["fornecedor_id"]),
                                  "veiculo_id": veiculo_id, "valor_veiculo": validos["valor_veiculo"],
                                  "data_operacao": dia, "status": "aprovada",
                                  "observacoes": v.texto_opcional(dados.get("observacoes"))}, usuario)
        repo.mudar_status(conn, id_, None, "aprovada", "Compra registrada", dia, usuario)
        repo.substituir_linhas(conn, id_, "compra_pagamentos", validos["pagamentos"], usuario)
        repo.substituir_linhas(conn, id_, "compra_debitos", validos["debitos"], usuario)
        repo.substituir_linhas(conn, id_, "compra_itens", validos["itens"], usuario)
        _efeitos(conn, id_, usuario)
        return id_


# ---------------------------------------------------------------- efeitos da compra (RN-07)


def _efeitos(conn: psycopg.Connection, id_: int, usuario: str) -> None:
    """Estoque, veículo em_preparacao e financeiro. Roda dentro da transação de quem chama."""
    compra = repo.obter(conn, id_)
    fornecedor = _exigir_fornecedor(conn, compra["fornecedor_id"], compra["tipo"])
    pagamentos, debitos = repo.pagamentos(conn, id_), repo.debitos(conn, id_)
    valores = resumo_valores(compra["valor_bruto"], debitos, pagamentos)
    if valores["liquido"] < 0:
        raise RegraNegocioError("Os débitos descontados são maiores que o valor da compra.")
    if valores["falta"] != 0:
        raise RegraNegocioError(
            f"A soma dos pagamentos ({moeda(valores['pago'])}) precisa fechar com o valor líquido "
            f"({moeda(valores['liquido'])}).")
    dia = compra["data_operacao"]
    origem = ORIGEM_ESTOQUE[compra["tipo"]]

    if compra["tipo"] == "veiculo":
        _exigir_ficha_cadastrada(conn, compra["veiculo_id"])
        descricao = f"Compra #{id_}: {compra['veiculo']} {compra['placa']}"
        estoque._entrada(conn, veiculo_id=compra["veiculo_id"], quantidade=1,
                         custo_unitario=compra["valor_veiculo"], origem=origem, documento_id=id_,
                         descricao=descricao, data_operacao=dia, usuario_email=usuario)
        repo_veiculos.mudar_status(conn, compra["veiculo_id"], "cadastrado", "em_preparacao",
                                   f"Compra #{id_} aprovada", usuario, dia)
    else:
        descricao = f"Compra #{id_}: acessórios de {fornecedor['nome']}"
        for item in repo.itens(conn, id_):
            estoque._entrada(conn, acessorio_id=item["acessorio_id"], quantidade=item["quantidade"],
                             custo_unitario=item["custo_unitario"], origem=origem, documento_id=id_,
                             descricao=f"Compra #{id_}: {item['codigo']} - {item['nome']}",
                             data_operacao=dia, usuario_email=usuario)

    for p in pagamentos:
        if p["forma"] == "parcelado":
            financeiro._gerar_contas_pagar(
                conn, fornecedor_id=fornecedor["id"], favorecido=fornecedor["nome"], descricao=descricao,
                origem=ORIGEM_PAGAR[compra["tipo"]], documento_id=id_, valor=p["valor"],
                parcelas=p["parcelas"], primeiro_vencimento=p["primeiro_vencimento"], data=dia, usuario=usuario)
        else:
            financeiro._lancar(conn, conta_id=p["conta_financeira_id"], tipo="saida", valor=p["valor"],
                               origem="compra", documento_id=id_,
                               descricao=f"{descricao} ({FORMAS[p['forma']]})", data=dia, usuario=usuario)

    for d in debitos:  # RN-06: só os descontados viram conta a pagar ao credor
        if d["descontado"]:
            financeiro._gerar_contas_pagar(
                conn, fornecedor_id=None, favorecido=d["credor"],
                descricao=f"{TIPOS_DEBITO[d['tipo']]} do veículo {compra['placa']} (compra #{id_})",
                origem="debito_veiculo", documento_id=id_, valor=d["valor"], parcelas=1,
                primeiro_vencimento=d["vencimento"] or dia, data=dia, usuario=usuario)


def aprovar(id_: int, usuario_email: str) -> None:
    """Aprova uma compra antiga ainda em rascunho (antes de a compra passar a ser registrada
    já aprovada). Usado por scripts/aprovar_rascunhos.py; as telas não criam rascunhos."""
    usuario = exigir_usuario(usuario_email)
    with erros_do_banco(), transacao() as conn:
        if repo.travar(conn, id_) is None:
            raise RegraNegocioError("Compra não encontrada.")
        compra = repo.obter(conn, id_)
        if compra["status"] != "rascunho":
            raise RegraNegocioError(f"Só compras em rascunho podem ser aprovadas (status: {STATUS[compra['status']]}).")
        _efeitos(conn, id_, usuario)
        repo.mudar_status(conn, id_, "rascunho", "aprovada", None, compra["data_operacao"], usuario)


# ---------------------------------------------------------------- cancelamento (estorno)


def recusar(id_: int, motivo: str, usuario_email: str) -> None:
    """Recusa uma compra antiga ainda em rascunho, sem efeitos (por exemplo, um rascunho de
    teste sem pagamento). Ela fica no histórico como recusada; nada é apagado."""
    usuario = exigir_usuario(usuario_email)
    motivo = v.texto_obrigatorio(motivo, "Motivo da recusa")
    with erros_do_banco(), transacao() as conn:
        compra = repo.travar(conn, id_)
        if compra is None or compra["status"] != "rascunho":
            raise RegraNegocioError("Só compras antigas em rascunho podem ser recusadas.")
        repo.mudar_status(conn, id_, "rascunho", "recusada", motivo, date.today(), usuario)


def cancelar(id_: int, motivo: str, usuario_email: str, data: date | str | None = None) -> None:
    """Cancela uma compra aprovada gerando estornos; nada é apagado nem sobrescrito."""
    usuario = exigir_usuario(usuario_email)
    motivo = v.texto_obrigatorio(motivo, "Motivo do cancelamento")
    with erros_do_banco(), transacao() as conn:
        if repo.travar(conn, id_) is None:
            raise RegraNegocioError("Compra não encontrada.")
        compra = repo.obter(conn, id_)
        if compra["status"] != "aprovada":
            raise RegraNegocioError("Só compras aprovadas podem ser canceladas.")
        dia = data_operacao(data, minima=compra["data_operacao"])
        texto = f"Cancelamento da compra #{id_}: {motivo}"

        if compra["tipo"] == "veiculo":
            veiculo = repo_veiculos.travar(conn, compra["veiculo_id"])
            if veiculo["status"] != "em_preparacao":
                raise RegraNegocioError(
                    f"O veículo já saiu da preparação (status: {veiculos.STATUS[veiculo['status']]}): "
                    "a compra não pode mais ser cancelada.")
            if preparacao._tem_preparacao(conn, compra["veiculo_id"]):
                raise RegraNegocioError("O veículo já tem serviços ou peças de preparação: cancele os serviços "
                                        "em aberto e devolva as peças antes de cancelar a compra.")

        financeiro._estornar_titulos(conn, [(ORIGEM_PAGAR[compra["tipo"]], id_), ("debito_veiculo", id_)],
                                     texto, usuario)
        # acessórios já consumidos: o banco recusa o estorno que deixaria saldo negativo
        estoque._estornar_documento(conn, ORIGEM_ESTOQUE[compra["tipo"]], id_, motivo, dia, usuario)
        if compra["tipo"] == "veiculo":
            repo_veiculos.mudar_status(conn, compra["veiculo_id"], "em_preparacao", "cadastrado", texto, usuario, dia)
        financeiro._estornar_movimentacoes(conn, "compra", id_, motivo, dia, usuario)
        repo.mudar_status(conn, id_, "aprovada", "cancelada", motivo, dia, usuario)


# ---------------------------------------------------------------- opções para os formulários


def opcoes_formulario(tipo: str) -> dict:
    with transacao() as conn:
        fornecedores = cadastros.listar(conn, "fornecedores", filtros={"tipo": FORNECEDOR_POR_TIPO[tipo]})
        contas = repo_financeiro.listar_contas(conn, None, False)
        dados = {"fornecedores": fornecedores, "contas": contas}
        if tipo == "veiculo":
            dados["fichas"] = repo_veiculos.listar(conn, status="cadastrado")
        else:
            dados["acessorios"] = cadastros.listar(conn, "acessorios")
        return dados
