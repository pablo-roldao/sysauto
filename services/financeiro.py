"""Financeiro (RN-25 a 28): contas financeiras, movimentações, aporte e transferência,
contas a pagar e a receber e suas baixas. Saldo de conta, valor pago e status de título
são sempre derivados (views), nunca gravados; correção só por estorno."""

from __future__ import annotations

import calendar
from datetime import date
from decimal import Decimal

import psycopg

from core.db import transacao
from repositories import financeiro as repo
from services import validacoes as v
from services._comum import data_operacao, erros_do_banco, exigir_usuario
from services.erros import RegraNegocioError

TIPOS_CONTA = {"caixa": "Caixa", "banco": "Conta bancária"}
STATUS_TITULO = {"aberta": "Aberta", "vencida": "Vencida", "quitada": "Quitada", "estornada": "Estornada"}
ORIGENS_PAGAR = {"compra_veiculo": "Compra de veículo", "debito_veiculo": "Débito do veículo",
                 "compra_acessorio": "Compra de acessórios", "servico_preparacao": "Serviço de preparação",
                 "devolucao_venda": "Devolução ao cliente", "despesa": "Despesa geral"}
ORIGENS_MOVIMENTO = {"compra": "Compra", "venda": "Venda", "aporte": "Aporte", "transferencia": "Transferência",
                     "baixa_pagar": "Pagamento de título", "baixa_receber": "Recebimento de título"}
TIPOS_OPERACAO = {"aporte": "Aporte / saldo inicial", "transferencia": "Transferência"}
ORIGENS_RECEBER = {"venda_cartao": "Cartão", "venda_financiamento": "Financiamento",
                   "retorno_financiamento": "Retorno de financiamento", "venda_parcelado": "Parcelado próprio"}

# ---------------------------------------------------------------- regras puras


def dividir_parcelas(valor: Decimal, parcelas: int) -> list[Decimal]:
    """Divide em N parcelas iguais; a sobra de centavos vai para a última."""
    if parcelas < 1:
        raise RegraNegocioError("Número de parcelas deve ser pelo menos 1.")
    base = (valor / parcelas).quantize(Decimal("0.01"), rounding="ROUND_DOWN")
    return [base] * (parcelas - 1) + [valor - base * (parcelas - 1)]


def somar_meses(dia: date, meses: int) -> date:
    """Mesmo dia N meses depois, limitado ao fim do mês (31/01 + 1 = 28/02)."""
    total = dia.month - 1 + meses
    ano, mes = dia.year + total // 12, total % 12 + 1
    return date(ano, mes, min(dia.day, calendar.monthrange(ano, mes)[1]))


# ---------------------------------------------------------------- contas financeiras (cadastro)


def validar_conta(dados: dict) -> dict:
    return {
        "nome": v.texto_obrigatorio(dados.get("nome"), "Nome"),
        "tipo": v.opcao(dados.get("tipo"), TIPOS_CONTA, "Tipo de conta"),
        "banco": v.texto_opcional(dados.get("banco")),
        "agencia": v.texto_opcional(dados.get("agencia")),
        "conta": v.texto_opcional(dados.get("conta")),
    }


def listar_contas(busca: str | None = None, incluir_inativos: bool = False) -> list[dict]:
    with transacao() as conn:
        return repo.listar_contas(conn, busca, incluir_inativos)


def criar_conta(dados: dict, usuario_email: str) -> int:
    usuario = exigir_usuario(usuario_email)
    limpos = validar_conta(dados)
    with erros_do_banco(), transacao() as conn:
        return repo.inserir_conta(conn, limpos, usuario)


def editar_conta(id_: int, dados: dict, usuario_email: str) -> None:
    usuario = exigir_usuario(usuario_email)
    limpos = validar_conta(dados)
    with erros_do_banco(), transacao() as conn:
        repo.atualizar_conta(conn, id_, limpos, usuario)


def excluir_conta(id_: int, usuario_email: str) -> str:
    usuario = exigir_usuario(usuario_email)
    with erros_do_banco(), transacao() as conn:
        return repo.excluir_ou_inativar_conta(conn, id_, usuario)


def reativar_conta(id_: int, usuario_email: str) -> None:
    usuario = exigir_usuario(usuario_email)
    with erros_do_banco(), transacao() as conn:
        repo.definir_conta_ativa(conn, id_, True, usuario)


# ---------------------------------------------------------------- uso interno pelos outros services


def _exigir_conta_ativa(conn: psycopg.Connection, conta_id: int) -> dict:
    conta = repo.obter_conta(conn, conta_id)
    if conta is None or not conta["ativo"]:
        nome = conta["nome"] if conta else f"#{conta_id}"
        raise RegraNegocioError(f"A conta financeira {nome} está inativa ou não existe.")
    return conta


def _lancar(conn: psycopg.Connection, *, conta_id: int, tipo: str, valor: Decimal, origem: str,
            documento_id: int, descricao: str, data: date, usuario: str) -> int:
    _exigir_conta_ativa(conn, conta_id)
    return repo.inserir_movimentacao(conn, conta_financeira_id=conta_id, tipo=tipo, valor=valor, origem=origem,
                                     documento_id=documento_id, descricao=descricao, data_operacao=data,
                                     usuario_email=usuario)


def _estornar_movimentacoes(conn: psycopg.Connection, origem: str, documento_id: int, motivo: str,
                            data: date, usuario: str) -> int:
    """Lança o contrário de cada movimentação ainda não estornada do documento (RN-28)."""
    movimentos = repo.movimentacoes_nao_estornadas(conn, origem, documento_id)
    for m in movimentos:
        repo.inserir_movimentacao(
            conn, conta_financeira_id=m["conta_financeira_id"],
            tipo="entrada" if m["tipo"] == "saida" else "saida", valor=m["valor"], origem=origem,
            documento_id=documento_id, descricao=f"Estorno: {m['descricao']} ({motivo})", data_operacao=data,
            usuario_email=usuario, estorno_de=m["id"],
        )
    return len(movimentos)


def _gerar_contas_pagar(conn: psycopg.Connection, *, fornecedor_id: int | None, favorecido: str, descricao: str,
                        origem: str, documento_id: int, valor: Decimal, parcelas: int, primeiro_vencimento: date,
                        data: date, usuario: str) -> list[int]:
    ids = []
    for i, parcela in enumerate(dividir_parcelas(valor, parcelas)):
        ids.append(repo.inserir_conta_pagar(conn, {
            "fornecedor_id": fornecedor_id, "favorecido": favorecido,
            "descricao": f"{descricao} ({i + 1}/{parcelas})" if parcelas > 1 else descricao,
            "origem": origem, "documento_id": documento_id, "parcela": i + 1, "total_parcelas": parcelas,
            "valor": parcela, "vencimento": somar_meses(primeiro_vencimento, i), "data_operacao": data,
        }, usuario))
    return ids


def _estornar_titulos(conn: psycopg.Connection, documentos: list[tuple[str, int]], motivo: str,
                      usuario: str) -> int:
    """Estorna os títulos dos documentos. Bloqueia se algum já tiver valor pago."""
    titulos = [t for t in repo.contas_pagar_dos_documentos(conn, documentos) if t["status"] != "estornada"]
    pagos = [t for t in titulos if t["valor_pago"] > 0]
    if pagos:
        raise RegraNegocioError(f"Há {len(pagos)} conta(s) a pagar com valor já pago: estorne as baixas antes.")
    repo.estornar_contas_pagar(conn, [t["id"] for t in titulos], motivo, usuario)
    return len(titulos)


def _gerar_contas_receber(conn: psycopg.Connection, *, cliente_id: int | None, fornecedor_id: int | None,
                          devedor: str, descricao: str, origem: str, documento_id: int, valor: Decimal,
                          parcelas: int, primeiro_vencimento: date, data: date, usuario: str) -> list[int]:
    ids = []
    for i, parcela in enumerate(dividir_parcelas(valor, parcelas)):
        ids.append(repo.inserir_conta_receber(conn, {
            "cliente_id": cliente_id, "fornecedor_id": fornecedor_id, "devedor": devedor,
            "descricao": f"{descricao} ({i + 1}/{parcelas})" if parcelas > 1 else descricao,
            "origem": origem, "documento_id": documento_id, "parcela": i + 1, "total_parcelas": parcelas,
            "valor": parcela, "vencimento": somar_meses(primeiro_vencimento, i), "data_operacao": data,
        }, usuario))
    return ids


def _estornar_titulos_receber(conn: psycopg.Connection, documentos: list[tuple[str, int]], motivo: str,
                              usuario: str) -> list[dict]:
    """Estorna os títulos a receber em aberto dos documentos. Devolve os que tinham valor
    recebido (o service decide: devolução ao cliente)."""
    titulos = [t for t in repo.contas_receber_dos_documentos(conn, documentos) if t["status"] != "estornada"]
    recebidos = [t for t in titulos if t["valor_recebido"] > 0]
    if recebidos:
        raise RegraNegocioError(
            f"Há {len(recebidos)} conta(s) a receber com valor já recebido: estorne as baixas antes.")
    repo.estornar_contas_receber(conn, [t["id"] for t in titulos], motivo, usuario)
    return titulos


# ---------------------------------------------------------------- baixas (RN-26)


def _valor_positivo(valor, campo: str = "Valor") -> Decimal:
    quantia = v.dinheiro(valor)
    if quantia <= 0:
        raise RegraNegocioError(f"{campo} deve ser maior que zero.")
    return quantia


def _baixar(conn: psycopg.Connection, tipo: str, titulo_id: int, valor: Decimal, conta_id: int, data: date,
            usuario: str) -> int:
    """Baixa total ou parcial: trava o título, confere o saldo e lança a movimentação."""
    titulo = repo.travar_titulo(conn, tipo, titulo_id)
    if titulo is None:
        raise RegraNegocioError("Título não encontrado.")
    if titulo["status"] == "estornada":
        raise RegraNegocioError("Título estornado não pode ser baixado.")
    if titulo["saldo"] <= 0:
        raise RegraNegocioError("O título já está quitado.")
    if valor > titulo["saldo"]:
        raise RegraNegocioError(f"O valor (R$ {valor}) passa do saldo do título (R$ {titulo['saldo']}).")
    if data < titulo["data_operacao"]:
        raise RegraNegocioError(f"A baixa não pode ser anterior a {titulo['data_operacao']:%d/%m/%Y}, "
                                "data em que o título foi gerado.")
    baixa_id = repo.inserir_baixa(conn, tipo=tipo, titulo_id=titulo_id, conta_financeira_id=conta_id, valor=valor,
                                  data_operacao=data, usuario_email=usuario)
    pessoa = titulo["favorecido"] if tipo == "pagar" else titulo["devedor"]
    _lancar(conn, conta_id=conta_id, tipo="saida" if tipo == "pagar" else "entrada", valor=valor,
            origem=f"baixa_{tipo}", documento_id=baixa_id,
            descricao=f"{'Pagamento a' if tipo == 'pagar' else 'Recebimento de'} {pessoa}: {titulo['descricao']}",
            data=data, usuario=usuario)
    return baixa_id


def _baixar_publico(tipo: str, titulo_id: int, valor, conta_id, usuario_email: str, data) -> int:
    usuario = exigir_usuario(usuario_email)
    quantia = _valor_positivo(valor)
    if not conta_id:
        raise RegraNegocioError("Escolha a conta financeira.")
    dia = data_operacao(data)
    with erros_do_banco(), transacao() as conn:
        return _baixar(conn, tipo, titulo_id, quantia, int(conta_id), dia, usuario)


def baixar_conta_pagar(titulo_id: int, valor, conta_id, usuario_email: str, data: date | str | None = None) -> int:
    return _baixar_publico("pagar", titulo_id, valor, conta_id, usuario_email, data)


def baixar_conta_receber(titulo_id: int, valor, conta_id, usuario_email: str, data: date | str | None = None) -> int:
    return _baixar_publico("receber", titulo_id, valor, conta_id, usuario_email, data)


def estornar_baixa(baixa_id: int, motivo: str, usuario_email: str, data: date | str | None = None) -> int:
    """Nova baixa de estorno referenciando a original + estorno da movimentação (RN-28)."""
    usuario = exigir_usuario(usuario_email)
    motivo = v.texto_obrigatorio(motivo, "Motivo do estorno")
    with erros_do_banco(), transacao() as conn:
        baixa = repo.obter_baixa(conn, baixa_id)
        if baixa is None:
            raise RegraNegocioError("Baixa não encontrada.")
        if baixa["estorno_de"] is not None:
            raise RegraNegocioError("Este lançamento já é um estorno.")
        if baixa["estornada"]:
            raise RegraNegocioError("Esta baixa já foi estornada.")
        tipo = "pagar" if baixa["conta_pagar_id"] else "receber"
        titulo_id = baixa["conta_pagar_id"] or baixa["conta_receber_id"]
        repo.travar_titulo(conn, tipo, titulo_id)
        dia = data_operacao(data, minima=baixa["data_operacao"])
        estorno_id = repo.inserir_baixa(conn, tipo=tipo, titulo_id=titulo_id,
                                        conta_financeira_id=baixa["conta_financeira_id"], valor=baixa["valor"],
                                        data_operacao=dia, usuario_email=usuario, estorno_de=baixa_id, motivo=motivo)
        _estornar_movimentacoes(conn, f"baixa_{tipo}", baixa_id, motivo, dia, usuario)
        return estorno_id


def baixas_do_titulo(tipo: str, titulo_id: int) -> list[dict]:
    with transacao() as conn:
        return repo.baixas_do_titulo(conn, tipo, titulo_id)


# ---------------------------------------------------------------- aporte e transferência (RN-25)


def registrar_aporte(conta_id, valor, descricao: str | None, usuario_email: str,
                     data: date | str | None = None) -> int:
    """Aporte de capital ou saldo inicial: entrada na conta, com documento próprio."""
    usuario = exigir_usuario(usuario_email)
    quantia = _valor_positivo(valor)
    if not conta_id:
        raise RegraNegocioError("Escolha a conta.")
    descricao = v.texto_opcional(descricao) or "Aporte"
    dia = data_operacao(data)
    with erros_do_banco(), transacao() as conn:
        id_ = repo.inserir_operacao(conn, {"tipo": "aporte", "conta_destino_id": int(conta_id), "valor": quantia,
                                           "descricao": descricao, "data_operacao": dia}, usuario)
        _lancar(conn, conta_id=int(conta_id), tipo="entrada", valor=quantia, origem="aporte", documento_id=id_,
                descricao=descricao, data=dia, usuario=usuario)
        return id_


def transferir(origem_id, destino_id, valor, descricao: str | None, usuario_email: str,
               data: date | str | None = None) -> int:
    usuario = exigir_usuario(usuario_email)
    quantia = _valor_positivo(valor)
    if not origem_id or not destino_id:
        raise RegraNegocioError("Escolha as contas de origem e de destino.")
    if int(origem_id) == int(destino_id):
        raise RegraNegocioError("Origem e destino precisam ser contas diferentes.")
    dia = data_operacao(data)
    with erros_do_banco(), transacao() as conn:
        origem, destino = _exigir_conta_ativa(conn, int(origem_id)), _exigir_conta_ativa(conn, int(destino_id))
        descricao = v.texto_opcional(descricao) or f"Transferência de {origem['nome']} para {destino['nome']}"
        id_ = repo.inserir_operacao(conn, {"tipo": "transferencia", "conta_origem_id": origem["id"],
                                           "conta_destino_id": destino["id"], "valor": quantia,
                                           "descricao": descricao, "data_operacao": dia}, usuario)
        _lancar(conn, conta_id=origem["id"], tipo="saida", valor=quantia, origem="transferencia", documento_id=id_,
                descricao=descricao, data=dia, usuario=usuario)
        _lancar(conn, conta_id=destino["id"], tipo="entrada", valor=quantia, origem="transferencia",
                documento_id=id_, descricao=descricao, data=dia, usuario=usuario)
        return id_


def estornar_operacao(id_: int, motivo: str, usuario_email: str, data: date | str | None = None) -> None:
    usuario = exigir_usuario(usuario_email)
    motivo = v.texto_obrigatorio(motivo, "Motivo do estorno")
    with erros_do_banco(), transacao() as conn:
        operacao = repo.travar_operacao(conn, id_)
        if operacao is None:
            raise RegraNegocioError("Operação não encontrada.")
        if operacao["estornada_em"] is not None:
            raise RegraNegocioError("Esta operação já foi estornada.")
        dia = data_operacao(data, minima=operacao["data_operacao"])
        _estornar_movimentacoes(conn, operacao["tipo"], id_, motivo, dia, usuario)
        repo.estornar_operacao(conn, id_, motivo, usuario)


def extrato(conta_id: int, inicio: date | None = None, fim: date | None = None) -> list[dict]:
    with transacao() as conn:
        return repo.extrato(conn, conta_id, inicio, fim)


# ---------------------------------------------------------------- consultas


def listar_contas_pagar(busca: str | None = None, status: str | None = None, origem: str | None = None,
                        vence_de: date | None = None, vence_ate: date | None = None) -> list[dict]:
    with transacao() as conn:
        return repo.listar_contas_pagar(conn, busca, status, origem, vence_de, vence_ate)


def listar_contas_receber(busca: str | None = None, status: str | None = None, origem: str | None = None,
                          vence_de: date | None = None, vence_ate: date | None = None) -> list[dict]:
    with transacao() as conn:
        return repo.listar_contas_receber(conn, busca, status, origem, vence_de, vence_ate)
