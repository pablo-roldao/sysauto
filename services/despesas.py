"""Despesas gerais (RN-27): aluguel, salários, impostos... Cada despesa é um documento que
gera N contas a pagar de origem 'despesa'; "já paga" cria o título e baixa na hora."""

from __future__ import annotations

from datetime import date

from core.db import transacao
from repositories import despesas as repo
from repositories import financeiro as repo_fin
from repositories import cadastros
from services import financeiro
from services import validacoes as v
from services._comum import data_opcional, data_operacao, erros_do_banco, exigir_usuario, inteiro
from services.erros import RegraNegocioError

CATEGORIAS = {"aluguel": "Aluguel", "salarios": "Salários", "impostos": "Impostos", "marketing": "Marketing",
              "utilidades": "Energia, água e internet", "outras": "Outras"}
SITUACOES = {"aberta": "Aberta", "vencida": "Vencida", "quitada": "Quitada", "cancelada": "Cancelada"}


def validar(dados: dict) -> dict:
    """Normaliza a despesa. Sem fornecedor, o favorecido é obrigatório."""
    valor = v.dinheiro(dados.get("valor"))
    if valor <= 0:
        raise RegraNegocioError("Valor deve ser maior que zero.")
    parcelas = inteiro(dados.get("parcelas") or 1, "Parcelas")
    if parcelas > 60:
        raise RegraNegocioError("No máximo 60 parcelas.")
    pago = bool(dados.get("ja_paga"))
    if pago and parcelas > 1:
        raise RegraNegocioError("Despesa já paga tem uma parcela só.")
    if pago and not dados.get("conta_financeira_id"):
        raise RegraNegocioError("Escolha a conta de onde saiu o pagamento.")
    return {
        "categoria": v.opcao(dados.get("categoria"), CATEGORIAS, "Categoria"),
        "descricao": v.texto_obrigatorio(dados.get("descricao"), "Descrição"),
        "fornecedor_id": int(dados["fornecedor_id"]) if dados.get("fornecedor_id") else None,
        "favorecido": v.texto_opcional(dados.get("favorecido")),
        "valor": valor,
        "parcelas": parcelas,
        "primeiro_vencimento": data_opcional(dados.get("primeiro_vencimento"), "1º vencimento"),
        "data_operacao": dados.get("data_operacao"),
        "ja_paga": pago,
        "conta_financeira_id": int(dados["conta_financeira_id"]) if pago else None,
    }


def listar(busca: str | None = None, categoria: str | None = None, situacao: str | None = None) -> list[dict]:
    with transacao() as conn:
        return repo.listar(conn, busca, categoria, situacao)


def detalhe(id_: int) -> dict:
    with transacao() as conn:
        despesa = repo.obter(conn, id_)
        if despesa is None:
            raise RegraNegocioError("Despesa não encontrada.")
        return {"despesa": despesa,
                "titulos": repo_fin.contas_pagar_dos_documentos(conn, [("despesa", id_)])}


def criar(dados: dict, usuario_email: str) -> int:
    usuario = exigir_usuario(usuario_email)
    d = validar(dados)
    dia = data_operacao(d["data_operacao"])
    vencimento = d["primeiro_vencimento"] or dia
    with erros_do_banco(), transacao() as conn:
        favorecido = d["favorecido"]
        if d["fornecedor_id"]:
            fornecedor = cadastros.obter(conn, "fornecedores", d["fornecedor_id"])
            if fornecedor is None or not fornecedor["ativo"]:
                raise RegraNegocioError("Fornecedor inativo ou inexistente.")
            favorecido = favorecido or fornecedor["nome"]
        if not favorecido:
            raise RegraNegocioError("Informe o favorecido ou escolha um fornecedor.")
        id_ = repo.inserir(conn, {
            "categoria": d["categoria"], "descricao": d["descricao"], "fornecedor_id": d["fornecedor_id"],
            "favorecido": favorecido, "valor": d["valor"], "parcelas": d["parcelas"],
            "primeiro_vencimento": vencimento, "data_operacao": dia}, usuario)
        titulos = financeiro._gerar_contas_pagar(
            conn, fornecedor_id=d["fornecedor_id"], favorecido=favorecido,
            descricao=f"{CATEGORIAS[d['categoria']]}: {d['descricao']}", origem="despesa", documento_id=id_,
            valor=d["valor"], parcelas=d["parcelas"], primeiro_vencimento=vencimento, data=dia, usuario=usuario)
        if d["ja_paga"]:
            financeiro._baixar(conn, "pagar", titulos[0], d["valor"], d["conta_financeira_id"], dia, usuario)
        return id_


def cancelar(id_: int, motivo: str, usuario_email: str) -> None:
    """Estorna os títulos (bloqueado se algum já tiver baixa: estorne a baixa antes)."""
    usuario = exigir_usuario(usuario_email)
    motivo = v.texto_obrigatorio(motivo, "Motivo do cancelamento")
    with erros_do_banco(), transacao() as conn:
        despesa = repo.travar(conn, id_)
        if despesa is None:
            raise RegraNegocioError("Despesa não encontrada.")
        if despesa["estornada_em"] is not None:
            raise RegraNegocioError("Esta despesa já foi cancelada.")
        financeiro._estornar_titulos(conn, [("despesa", id_)], motivo, usuario)
        repo.cancelar(conn, id_, motivo, usuario)


def opcoes() -> dict:
    """Fornecedores ativos e contas ativas para o formulário."""
    with transacao() as conn:
        return {"fornecedores": cadastros.listar(conn, "fornecedores"),
                "contas": repo_fin.listar_contas(conn, None, False)}
