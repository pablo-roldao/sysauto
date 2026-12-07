"""Financeiro (RN-25, RN-26, RN-28): contas financeiras, movimentações e contas a pagar.
Saldo de conta e status de título são sempre derivados (views), nunca gravados."""

from __future__ import annotations

import calendar
from datetime import date
from decimal import Decimal

import psycopg

from core.db import transacao
from repositories import financeiro as repo
from services import validacoes as v
from services._comum import erros_do_banco, exigir_usuario
from services.erros import RegraNegocioError

TIPOS_CONTA = {"caixa": "Caixa", "banco": "Conta bancária"}
STATUS_TITULO = {"aberta": "Aberta", "vencida": "Vencida", "quitada": "Quitada", "estornada": "Estornada"}
ORIGENS_PAGAR = {"compra_veiculo": "Compra de veículo", "debito_veiculo": "Débito do veículo",
                 "compra_acessorio": "Compra de acessórios", "servico_preparacao": "Serviço de preparação",
                 "devolucao_venda": "Devolução ao cliente"}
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


# ---------------------------------------------------------------- consultas


def listar_contas_pagar(busca: str | None = None, status: str | None = None,
                        origem: str | None = None) -> list[dict]:
    with transacao() as conn:
        return repo.listar_contas_pagar(conn, busca, status, origem)


def listar_contas_receber(busca: str | None = None, status: str | None = None,
                          origem: str | None = None) -> list[dict]:
    with transacao() as conn:
        return repo.listar_contas_receber(conn, busca, status, origem)
