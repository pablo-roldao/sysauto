"""Vendas de veículos e acessórios (RN-17 a 24, RN-34).

Orçamento com validade reserva os veículos e aceita sinal (entra no caixa na hora). A
aprovação, numa única transação, baixa o estoque, dá entrada nos usados da troca, lança o
caixa e gera as contas a receber (cartão, financiamento + retorno, parcelado próprio). O
cancelamento nunca apaga: gera estornos e devolve ao cliente o que ele já pagou."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

import psycopg

from core.db import transacao
from repositories import cadastros
from repositories import estoque as repo_estoque
from repositories import financeiro as repo_financeiro
from repositories import usuarios as repo_usuarios
from repositories import vendas as repo
from repositories import veiculos as repo_veiculos
from services import estoque, financeiro, preparacao, veiculos
from services import validacoes as v
from services._comum import data_opcional, data_operacao, erros_do_banco, exigir_usuario, inteiro, linha_vazia
from services.erros import RegraNegocioError

STATUS = {"orcamento": "Orçamento", "aprovada": "Aprovada", "recusada": "Recusada", "cancelada": "Cancelada"}
SITUACOES = {**STATUS, "vencido": "Orçamento vencido"}
A_VISTA = {"dinheiro": "Dinheiro", "pix": "PIX", "transferencia": "Transferência"}
FORMAS = {**A_VISTA, "cartao": "Cartão", "financiamento": "Financiamento", "parcelado": "Parcelado próprio",
          "troca": "Troca"}
ORIGENS_RECEBER = ("venda_cartao", "venda_financiamento", "retorno_financiamento", "venda_parcelado")
OPERADORA_CARTAO = "Operadora de cartão"


# ---------------------------------------------------------------- validação (sem banco)


def validar_itens(linhas: list[dict]) -> list[dict]:
    """Linhas com `veiculo_id` (quantidade 1) ou `acessorio_id` + quantidade; preço > 0."""
    limpos = []
    for n, linha in enumerate([l for l in linhas if not linha_vazia(l)], start=1):
        preco = v.dinheiro(linha.get("preco_unitario"))
        if preco <= 0:
            raise RegraNegocioError(f"Preço do item {n} deve ser maior que zero.")
        if linha.get("veiculo_id"):
            limpos.append({"veiculo_id": int(linha["veiculo_id"]), "acessorio_id": None, "quantidade": 1,
                           "preco_unitario": preco})
        elif linha.get("acessorio_id"):
            limpos.append({"veiculo_id": None, "acessorio_id": int(linha["acessorio_id"]),
                           "quantidade": inteiro(linha.get("quantidade"), f"Quantidade do item {n}"),
                           "preco_unitario": preco})
        else:
            raise RegraNegocioError(f"Escolha o veículo ou o acessório do item {n}.")
    return limpos


def validar_pagamentos(linhas: list[dict]) -> list[dict]:
    """Pagamentos do orçamento (o sinal é registrado à parte). A troca traz `veiculo_id`
    (ficha 'cadastrado') ou `veiculo_novo` (dados da ficha, criada ao salvar)."""
    limpos = []
    for n, linha in enumerate([l for l in linhas if not linha_vazia(l)], start=1):
        forma = v.opcao(linha.get("forma"), FORMAS, f"Forma do pagamento {n}")
        valor = v.dinheiro(linha.get("valor"))
        if valor <= 0:
            raise RegraNegocioError(f"Valor do pagamento {n} deve ser maior que zero.")
        p = {"forma": forma, "valor": valor, "conta_financeira_id": None, "parcelas": None,
             "primeiro_vencimento": None, "fornecedor_id": None, "percentual_retorno": None, "veiculo_id": None}
        rotulo = f"pagamento {n} ({FORMAS[forma]})"
        if forma in A_VISTA:
            if not linha.get("conta_financeira_id"):
                raise RegraNegocioError(f"Escolha a conta financeira do {rotulo}.")
            p["conta_financeira_id"] = int(linha["conta_financeira_id"])
        elif forma in ("cartao", "parcelado"):
            p["parcelas"] = inteiro(linha.get("parcelas") or 1, f"Parcelas do {rotulo}")
            if p["parcelas"] > (12 if forma == "cartao" else 60):
                raise RegraNegocioError(f"Parcelas do {rotulo}: no máximo {12 if forma == 'cartao' else 60}.")
            p["primeiro_vencimento"] = data_opcional(linha.get("primeiro_vencimento"), f"1º vencimento do {rotulo}")
            if p["primeiro_vencimento"] is None:
                raise RegraNegocioError(f"Informe o 1º vencimento do {rotulo}.")
        elif forma == "financiamento":
            if not linha.get("fornecedor_id"):
                raise RegraNegocioError(f"Escolha a financeira do {rotulo}.")
            p["fornecedor_id"] = int(linha["fornecedor_id"])
            percentual = v.dinheiro(linha.get("percentual_retorno") if linha.get("percentual_retorno")
                                    not in (None, "") else "0")
            if not 0 <= percentual <= 100:
                raise RegraNegocioError(f"O percentual de retorno do {rotulo} deve estar entre 0 e 100.")
            p["percentual_retorno"] = percentual
            p["primeiro_vencimento"] = data_opcional(linha.get("primeiro_vencimento"), f"Vencimento do {rotulo}")
            if p["primeiro_vencimento"] is None:
                raise RegraNegocioError(f"Informe quando a financeira paga o {rotulo}.")
        else:  # troca
            if linha.get("veiculo_novo"):
                veiculos.validar(linha["veiculo_novo"])
                p["veiculo_novo"] = linha["veiculo_novo"]
            elif linha.get("veiculo_id"):
                p["veiculo_id"] = int(linha["veiculo_id"])
            else:
                raise RegraNegocioError(f"Informe o veículo recebido no {rotulo}.")
        limpos.append(p)
    return limpos


def resumo_valores(itens: list[dict], pagamentos: list[dict]) -> dict:
    """Total, pago e diferença. Pagamento acima do total só vale até o valor da troca: o
    excedente vira devolução ao cliente (RN-21)."""
    total = sum((Decimal(i["quantidade"]) * i["preco_unitario"] for i in itens), Decimal("0"))
    pago = sum((p["valor"] for p in pagamentos), Decimal("0"))
    troca = sum((p["valor"] for p in pagamentos if p["forma"] == "troca"), Decimal("0"))
    falta = total - pago
    devolucao = -falta if falta < 0 else Decimal("0")
    return {"total": total, "pago": pago, "troca": troca, "falta": falta, "devolucao": devolucao,
            "fecha": falta == 0 or (falta < 0 and devolucao <= troca)}


def retorno_financiamento(valor: Decimal, percentual: Decimal) -> Decimal:
    return (valor * percentual / 100).quantize(Decimal("0.01"))


# ---------------------------------------------------------------- consultas


def listar(busca: str | None = None, situacao: str | None = None) -> list[dict]:
    with transacao() as conn:
        return repo.listar(conn, busca, situacao)


def _documentos_receber(id_: int) -> list[tuple[str, int]]:
    return [(origem, id_) for origem in ORIGENS_RECEBER]


def detalhe(id_: int) -> dict:
    with transacao() as conn:
        venda = repo.obter(conn, id_)
        if venda is None:
            raise RegraNegocioError("Venda não encontrada.")
        itens = repo.itens(conn, id_)
        for item in itens:
            if item["veiculo_id"]:
                item["margem"] = item["preco_unitario"] - item["custo_veiculo"]
        return {
            "venda": venda,
            "itens": itens,
            "pagamentos": repo.pagamentos(conn, id_),
            "historico": repo.historico(conn, id_),
            "movimentacoes_estoque": (repo_estoque.do_documento(conn, "venda", id_)
                                      + repo_estoque.do_documento(conn, "troca", id_)),
            "movimentacoes_financeiras": repo_financeiro.movimentacoes_do_documento(conn, "venda", id_),
            "contas_receber": repo_financeiro.contas_receber_dos_documentos(conn, _documentos_receber(id_)),
            "contas_pagar": repo_financeiro.contas_pagar_dos_documentos(conn, [("devolucao_venda", id_)]),
        }


def opcoes_formulario() -> dict:
    with transacao() as conn:
        fornecedores = cadastros.listar(conn, "fornecedores")
        return {
            "clientes": cadastros.listar(conn, "clientes"),
            "vendedores": cadastros.listar(conn, "vendedores"),
            "veiculos": repo.veiculos_disponiveis(conn),
            "acessorios": [a for a in repo_estoque.listar_acessorios(conn, None, False)],
            "contas": repo_financeiro.listar_contas(conn, None, False),
            "financeiras": [f for f in fornecedores if f["tipo"] == "financeira"],
            "fichas": repo_veiculos.listar(conn, status="cadastrado"),
        }


# ---------------------------------------------------------------- reservas (RN-19)


def _liberar_vencidas(conn: psycopg.Connection, usuario: str) -> int:
    liberados = 0
    for r in repo.orcamentos_vencidos_com_reserva(conn):
        repo_veiculos.mudar_status(conn, r["veiculo_id"], "reservado", "disponivel",
                                   f"Orçamento #{r['venda_id']} vencido", usuario,
                                   r["valido_ate"] + timedelta(days=1))
        liberados += 1
    return liberados


def liberar_reservas_vencidas(usuario_email: str) -> int:
    """Devolve a 'disponivel' os veículos de orçamentos vencidos. Roda ao abrir as telas de
    Vendas e Veículos e no início das operações de venda (não há processo agendado)."""
    usuario = exigir_usuario(usuario_email)
    with erros_do_banco(), transacao() as conn:
        return _liberar_vencidas(conn, usuario)


# ---------------------------------------------------------------- orçamento


def _exigir_ativo(conn: psycopg.Connection, tabela: str, id_, rotulo: str) -> dict:
    registro = cadastros.obter(conn, tabela, int(id_)) if id_ else None
    if registro is None or not registro["ativo"]:
        raise RegraNegocioError(f"Escolha um {rotulo} ativo.")
    return registro


def _exigir_ficha_troca(conn: psycopg.Connection, veiculo_id: int, venda_id: int | None) -> dict:
    veiculo = repo_veiculos.travar(conn, veiculo_id)
    if veiculo is None or not veiculo["ativo"] or veiculo["status"] != "cadastrado":
        raise RegraNegocioError("O veículo da troca precisa ser uma ficha ativa com status 'Cadastrado'.")
    if repo.troca_em_outra_venda(conn, veiculo_id, venda_id):
        raise RegraNegocioError(f"O veículo {veiculo['placa']} já é a troca de outra venda.")
    return veiculo


def _validar(dados: dict, validade_padrao: int | None = None) -> tuple[date, int, list[dict], list[dict]]:
    dia = data_operacao(dados.get("data_operacao"))
    bruto = dados.get("validade_dias") if dados.get("validade_dias") not in (None, "") else validade_padrao
    validade = inteiro(bruto, "Validade (dias)")
    if validade > 60:
        raise RegraNegocioError("A validade do orçamento é de no máximo 60 dias.")
    itens = validar_itens(dados.get("itens") or [])
    if not itens:
        raise RegraNegocioError("Inclua pelo menos um veículo ou acessório.")
    return dia, validade, itens, validar_pagamentos(dados.get("pagamentos") or [])


def salvar_orcamento(id_: int | None, dados: dict, usuario_email: str) -> int:
    """Cria ou edita um orçamento: reserva os veículos novos, libera os retirados e troca os
    pagamentos (menos o sinal, que já está no caixa)."""
    usuario = exigir_usuario(usuario_email)
    dia, validade, itens, pagamentos = _validar(dados)
    with erros_do_banco(), transacao() as conn:
        id_ = _salvar(conn, id_, dados, dia, validade, itens, pagamentos, usuario)
        _liberar_vencidas(conn, usuario)  # orçamento retroativo já vencido (carga histórica) não segura o carro
        return id_


def fechar(dados: dict, usuario_email: str) -> int:
    """Venda direta (RN-17): grava e aprova numa única transação, sem passar por orçamento
    aberto. Mesmas regras da aprovação: pagamentos fechando com o total, RN-34 e troca."""
    usuario = exigir_usuario(usuario_email)
    dia, validade, itens, pagamentos = _validar(dados, validade_padrao=1)
    with erros_do_banco(), transacao() as conn:
        id_ = _salvar(conn, None, dados, dia, validade, itens, pagamentos, usuario, "Venda direta")
        _aprovar(conn, id_, usuario, dia)
        return id_


def _salvar(conn: psycopg.Connection, id_: int | None, dados: dict, dia: date, validade: int, itens: list[dict],
            pagamentos: list[dict], usuario: str, motivo: str = "Orçamento registrado") -> int:
    _liberar_vencidas(conn, usuario)
    anteriores: set[int] = set()
    if id_ is not None:
        atual = repo.travar(conn, id_)
        if atual is None:
            raise RegraNegocioError("Venda não encontrada.")
        if atual["status"] != "orcamento":
            raise RegraNegocioError("Só orçamentos podem ser editados.")
        if atual["valido_ate"] < date.today():
            raise RegraNegocioError("Orçamento vencido não pode ser editado: recuse e faça outro.")
        anteriores = {i["veiculo_id"] for i in repo.itens(conn, id_) if i["veiculo_id"]}
    cliente = _exigir_ativo(conn, "clientes", dados.get("cliente_id"), "cliente")
    vendedor = _exigir_ativo(conn, "vendedores", dados.get("vendedor_id"), "vendedor")
    cabecalho = {"cliente_id": cliente["id"], "vendedor_id": vendedor["id"], "data_operacao": dia,
                 "validade_dias": validade, "observacoes": v.texto_opcional(dados.get("observacoes"))}
    if id_ is None:
        id_ = repo.inserir(conn, cabecalho, usuario)
        repo.mudar_status(conn, id_, None, "orcamento", motivo, dia, usuario)
    else:
        repo.atualizar(conn, id_, cabecalho, usuario)

    novos = {i["veiculo_id"] for i in itens if i["veiculo_id"]}
    for veiculo_id in sorted(novos - anteriores):  # ordem fixa: evita deadlock entre reservas
        veiculo = repo_veiculos.travar(conn, veiculo_id)
        if veiculo is None or not veiculo["ativo"] or veiculo["status"] != "disponivel":
            placa = veiculo["placa"] if veiculo else f"#{veiculo_id}"
            raise RegraNegocioError(f"O veículo {placa} não está disponível para venda.")
        repo_veiculos.mudar_status(conn, veiculo_id, "disponivel", "reservado", f"Orçamento #{id_}",
                                   usuario, dia)
    for veiculo_id in sorted(anteriores - novos):
        veiculo = repo_veiculos.travar(conn, veiculo_id)
        if veiculo["status"] == "reservado":
            repo_veiculos.mudar_status(conn, veiculo_id, "reservado", "disponivel",
                                       f"Retirado do orçamento #{id_}", usuario, date.today())
    for item in itens:
        if item["acessorio_id"]:
            _exigir_ativo(conn, "acessorios", item["acessorio_id"], "acessório")

    for p in pagamentos:
        if p["forma"] == "troca":
            if "veiculo_novo" in p:
                p["veiculo_id"] = veiculos._criar(conn, p.pop("veiculo_novo"), usuario,
                                                  f"Cadastro na troca (orçamento #{id_})")
            else:
                _exigir_ficha_troca(conn, p["veiculo_id"], id_)
            if p["veiculo_id"] in novos:
                raise RegraNegocioError("O veículo da troca não pode ser um dos veículos vendidos.")

    repo.substituir_itens(conn, id_, itens, usuario)
    repo.substituir_pagamentos(conn, id_, pagamentos, usuario)
    venda = repo.obter(conn, id_)
    if venda["sinal"] > venda["total"]:
        raise RegraNegocioError("O sinal já recebido é maior que o novo total do orçamento.")
    return id_


def registrar_sinal(id_: int, dados: dict, usuario_email: str) -> int:
    """Sinal (RN-19): dinheiro, PIX ou transferência, lançado no caixa na hora."""
    usuario = exigir_usuario(usuario_email)
    forma = v.opcao(dados.get("forma"), A_VISTA, "Forma do sinal")
    valor = v.dinheiro(dados.get("valor"))
    if valor <= 0:
        raise RegraNegocioError("O valor do sinal deve ser maior que zero.")
    if not dados.get("conta_financeira_id"):
        raise RegraNegocioError("Escolha a conta que recebe o sinal.")
    with erros_do_banco(), transacao() as conn:
        atual = repo.travar(conn, id_)
        if atual is None or atual["status"] != "orcamento":
            raise RegraNegocioError("Sinal só pode ser registrado em orçamento.")
        venda = repo.obter(conn, id_)
        dia = data_operacao(dados.get("data_operacao"), minima=venda["data_operacao"])
        if venda["situacao"] == "vencido" or dia > venda["valido_ate"]:
            raise RegraNegocioError("O orçamento está vencido.")
        if venda["sinal"] + valor > venda["total"]:
            raise RegraNegocioError("O sinal não pode passar do total do orçamento.")
        conta_id = int(dados["conta_financeira_id"])
        pagamento_id = repo.inserir_pagamento(conn, {"venda_id": id_, "forma": forma, "valor": valor, "sinal": True,
                                                     "conta_financeira_id": conta_id, "data_operacao": dia}, usuario)
        financeiro._lancar(conn, conta_id=conta_id, tipo="entrada", valor=valor, origem="venda", documento_id=id_,
                           descricao=f"Sinal do orçamento #{id_} ({venda['cliente']}, {A_VISTA[forma]})",
                           data=dia, usuario=usuario)
        return pagamento_id


def _devolver_ao_cliente(conn: psycopg.Connection, venda: dict, valor: Decimal, motivo: str, dia: date,
                         usuario: str) -> None:
    if valor > 0:
        financeiro._gerar_contas_pagar(
            conn, fornecedor_id=None, favorecido=venda["cliente"], descricao=f"Devolução ao cliente: {motivo}",
            origem="devolucao_venda", documento_id=venda["id"], valor=valor, parcelas=1,
            primeiro_vencimento=dia, data=dia, usuario=usuario)


def recusar(id_: int, motivo: str | None, usuario_email: str, data: date | str | None = None) -> None:
    """Orçamento (vencido ou não) → recusada: libera os veículos; o sinal vira devolução."""
    usuario = exigir_usuario(usuario_email)
    with erros_do_banco(), transacao() as conn:
        atual = repo.travar(conn, id_)
        if atual is None or atual["status"] != "orcamento":
            raise RegraNegocioError("Só orçamentos podem ser recusados.")
        venda = repo.obter(conn, id_)
        dia = data_operacao(data, minima=venda["data_operacao"])
        motivo = v.texto_opcional(motivo)
        _liberar_vencidas(conn, usuario)
        for item in repo.itens(conn, id_):
            if item["veiculo_id"] and not repo.reservado_por_outro(conn, item["veiculo_id"], id_):
                veiculo = repo_veiculos.travar(conn, item["veiculo_id"])
                if veiculo["status"] == "reservado":
                    repo_veiculos.mudar_status(conn, veiculo["id"], "reservado", "disponivel",
                                               f"Orçamento #{id_} recusado", usuario, dia)
        _devolver_ao_cliente(conn, venda, venda["sinal"], f"sinal do orçamento #{id_} recusado", dia, usuario)
        repo.mudar_status(conn, id_, "orcamento", "recusada", motivo, dia, usuario)


# ---------------------------------------------------------------- aprovação (RN-23)


def _perfil(conn: psycopg.Connection, usuario: str) -> str | None:
    operador = repo_usuarios.usuario_por_email(conn, usuario)
    return operador["perfil"] if operador and operador["ativo"] else None


def aprovar(id_: int, usuario_email: str, data: date | str | None = None) -> None:
    """Numa única transação: veículos vendidos, baixa de acessórios, entrada dos usados da
    troca, caixa, contas a receber, receita de retorno e devolução do excedente da troca."""
    usuario = exigir_usuario(usuario_email)
    with erros_do_banco(), transacao() as conn:
        _aprovar(conn, id_, usuario, data)


def _aprovar(conn: psycopg.Connection, id_: int, usuario: str, data: date | str | None) -> None:
    atual = repo.travar(conn, id_)
    if atual is None:
        raise RegraNegocioError("Venda não encontrada.")
    if atual["status"] != "orcamento":
        raise RegraNegocioError(f"Só orçamentos podem ser aprovados (status: {STATUS[atual['status']]}).")
    venda = repo.obter(conn, id_)
    dia = data_operacao(data, minima=venda["data_operacao"])
    if dia > venda["valido_ate"]:
        raise RegraNegocioError(f"O orçamento venceu em {venda['valido_ate']:%d/%m/%Y} e não pode ser aprovado.")
    itens, pagamentos = repo.itens(conn, id_), repo.pagamentos(conn, id_)
    valores = resumo_valores(itens, pagamentos)
    if not valores["fecha"]:
        if valores["falta"] > 0:
            raise RegraNegocioError(f"Faltam R$ {valores['falta']} para os pagamentos fecharem com o total "
                                    f"(R$ {valores['total']}).")
        raise RegraNegocioError("Os pagamentos passam do total, e o excedente só é aceito até o valor da troca.")

    vendidos = [i for i in itens if i["veiculo_id"]]
    for item in vendidos:
        veiculo = repo_veiculos.travar(conn, item["veiculo_id"])
        if (not veiculo["ativo"] or veiculo["status"] != "reservado"
                or repo.reservado_por_outro(conn, item["veiculo_id"], id_)):
            raise RegraNegocioError(f"O veículo {veiculo['placa']} não está mais reservado para este orçamento.")
    abaixo = [i["placa"] for i in vendidos if i["preco_unitario"] < i["custo_veiculo"]]
    if abaixo and _perfil(conn, usuario) != "admin":  # RN-34
        raise RegraNegocioError(f"Venda abaixo do custo total ({', '.join(abaixo)}): só um administrador "
                                "pode aprovar.")
    cliente = cadastros.obter(conn, "clientes", venda["cliente_id"])
    descricao = f"Venda #{id_} ({cliente['nome']})"

    for item in vendidos:
        estoque._saida_veiculo(conn, item["veiculo_id"], max(item["custo_aquisicao"], Decimal("0")),
                               origem="venda", documento_id=id_,
                               descricao=f"Venda #{id_}: {item['veiculo']} {item['placa']}", data=dia,
                               usuario=usuario)
        repo_veiculos.mudar_status(conn, item["veiculo_id"], "reservado", "vendido", f"Venda #{id_} aprovada",
                                   usuario, dia)
    for item in itens:
        if item["acessorio_id"]:  # saldo insuficiente: o banco recusa e nada é gravado
            estoque._saida_acessorio(conn, item["acessorio_id"], item["quantidade"], origem="venda",
                                     documento_id=id_, descricao=f"Venda #{id_}: {item['codigo']}",
                                     data=dia, usuario=usuario)

    for p in pagamentos:
        forma = p["forma"]
        if p["sinal"]:
            continue  # já entrou no caixa quando foi registrado
        if forma in A_VISTA:
            financeiro._lancar(conn, conta_id=p["conta_financeira_id"], tipo="entrada", valor=p["valor"],
                               origem="venda", documento_id=id_, descricao=f"{descricao}, {FORMAS[forma]}",
                               data=dia, usuario=usuario)
        elif forma == "cartao":
            financeiro._gerar_contas_receber(
                conn, cliente_id=None, fornecedor_id=None, devedor=OPERADORA_CARTAO,
                descricao=f"{descricao}, cartão", origem="venda_cartao", documento_id=id_, valor=p["valor"],
                parcelas=p["parcelas"], primeiro_vencimento=p["primeiro_vencimento"], data=dia, usuario=usuario)
        elif forma == "parcelado":
            financeiro._gerar_contas_receber(
                conn, cliente_id=cliente["id"], fornecedor_id=None, devedor=cliente["nome"],
                descricao=f"{descricao}, parcelado", origem="venda_parcelado", documento_id=id_,
                valor=p["valor"], parcelas=p["parcelas"], primeiro_vencimento=p["primeiro_vencimento"],
                data=dia, usuario=usuario)
        elif forma == "financiamento":
            financeira = cadastros.obter(conn, "fornecedores", p["fornecedor_id"])
            if financeira is None or not financeira["ativo"] or financeira["tipo"] != "financeira":
                raise RegraNegocioError("O financiamento precisa de uma financeira ativa.")
            comum = {"cliente_id": None, "fornecedor_id": financeira["id"], "devedor": financeira["nome"],
                     "documento_id": id_, "parcelas": 1, "primeiro_vencimento": p["primeiro_vencimento"],
                     "data": dia, "usuario": usuario}
            financeiro._gerar_contas_receber(conn, descricao=f"{descricao}, valor financiado",
                                             origem="venda_financiamento", valor=p["valor"], **comum)
            retorno = retorno_financiamento(p["valor"], p["percentual_retorno"])
            if retorno > 0:
                financeiro._gerar_contas_receber(
                    conn, descricao=f"{descricao}, retorno de {p['percentual_retorno']}%",
                    origem="retorno_financiamento", valor=retorno, **comum)
        else:  # troca (RN-21)
            usado = _exigir_ficha_troca(conn, p["veiculo_id"], id_)
            estoque._entrada(conn, veiculo_id=usado["id"], quantidade=1, custo_unitario=p["valor"],
                             origem="troca", documento_id=id_,
                             descricao=f"Troca na venda #{id_}: {p['veiculo_troca']} {usado['placa']}",
                             data_operacao=dia, usuario_email=usuario)
            repo_veiculos.mudar_status(conn, usado["id"], "cadastrado", "em_preparacao",
                                       f"Recebido na troca (venda #{id_})", usuario, dia)

    _devolver_ao_cliente(conn, venda, valores["devolucao"], f"excedente da troca na venda #{id_}", dia, usuario)
    repo.definir_data_venda(conn, id_, dia, usuario)
    repo.mudar_status(conn, id_, "orcamento", "aprovada", None, dia, usuario)


# ---------------------------------------------------------------- cancelamento (RN-24)


def cancelar(id_: int, motivo: str, usuario_email: str, data: date | str | None = None) -> None:
    """Estorna tudo o que a aprovação gerou; o que o cliente já pagou vira devolução."""
    usuario = exigir_usuario(usuario_email)
    motivo = v.texto_obrigatorio(motivo, "Motivo do cancelamento")
    with erros_do_banco(), transacao() as conn:
        atual = repo.travar(conn, id_)
        if atual is None or atual["status"] != "aprovada":
            raise RegraNegocioError("Só vendas aprovadas podem ser canceladas.")
        venda = repo.obter(conn, id_)
        dia = data_operacao(data, minima=venda["data_venda"])
        texto = f"Cancelamento da venda #{id_}: {motivo}"

        trocas = [p for p in repo.pagamentos(conn, id_) if p["forma"] == "troca"]
        for p in trocas:
            usado = repo_veiculos.travar(conn, p["veiculo_id"])
            if usado["status"] in ("reservado", "vendido"):
                raise RegraNegocioError(f"O veículo da troca {usado['placa']} já foi "
                                        f"{'vendido' if usado['status'] == 'vendido' else 'reservado'}: "
                                        "a venda não pode ser cancelada.")
            if preparacao._tem_preparacao(conn, usado["id"]):
                raise RegraNegocioError(f"O veículo da troca {usado['placa']} já tem serviços ou peças de "
                                        "preparação: a venda não pode ser cancelada.")

        financeiro._estornar_titulos_receber(conn, _documentos_receber(id_), texto, usuario)
        financeiro._estornar_titulos(conn, [("devolucao_venda", id_)], texto, usuario)
        estoque._estornar_documento(conn, "venda", id_, motivo, dia, usuario)
        estoque._estornar_documento(conn, "troca", id_, motivo, dia, usuario)
        for item in repo.itens(conn, id_):
            if item["veiculo_id"]:
                repo_veiculos.mudar_status(conn, item["veiculo_id"], "vendido", "disponivel", texto, usuario, dia)
        for p in trocas:
            usado = repo_veiculos.travar(conn, p["veiculo_id"])
            repo_veiculos.mudar_status(conn, usado["id"], usado["status"], "cadastrado", texto, usuario, dia)

        recebido = sum((m["valor"] if m["tipo"] == "entrada" else -m["valor"]
                        for m in repo_financeiro.movimentacoes_nao_estornadas(conn, "venda", id_)), Decimal("0"))
        _devolver_ao_cliente(conn, venda, recebido, f"venda #{id_} cancelada", dia, usuario)
        repo.mudar_status(conn, id_, "aprovada", "cancelada", motivo, dia, usuario)


# ---------------------------------------------------------------- recibo


def recibo(id_: int) -> dict:
    """Dados do recibo (só venda aprovada); o HTML sai de services/recibo.py."""
    dados = detalhe(id_)
    if dados["venda"]["status"] != "aprovada":
        raise RegraNegocioError("O recibo só existe para venda aprovada.")
    with transacao() as conn:
        dados["cliente"] = cadastros.obter(conn, "clientes", dados["venda"]["cliente_id"])
    return dados
