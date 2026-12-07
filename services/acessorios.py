"""Acessórios e peças (RN-16). Quantidade em estoque virá das movimentações."""

from __future__ import annotations

from core.db import transacao
from repositories import cadastros as repo
from repositories import estoque as repo_estoque
from services import validacoes as v
from services._comum import erros_do_banco, exigir_usuario

TABELA = "acessorios"


def validar(dados: dict) -> dict:
    return {
        "codigo": v.texto_obrigatorio(dados.get("codigo"), "Código").upper(),
        "nome": v.texto_obrigatorio(dados.get("nome"), "Nome"),
        "descricao": v.texto_opcional(dados.get("descricao")),
        "preco_venda": v.preco(dados.get("preco_venda")),
        "estoque_minimo": v.estoque_minimo(dados.get("estoque_minimo")),
    }


def listar(busca: str | None = None, incluir_inativos: bool = False, abaixo_minimo: bool = False) -> list[dict]:
    """Acessórios com saldo, custo médio e valor em estoque (derivados do livro-razão)."""
    with transacao() as conn:
        return repo_estoque.listar_acessorios(conn, busca, incluir_inativos, abaixo_minimo)


def criar(dados: dict, usuario_email: str) -> int:
    usuario = exigir_usuario(usuario_email)
    limpos = validar(dados)
    with erros_do_banco(), transacao() as conn:
        return repo.inserir(conn, TABELA, limpos, usuario)


def editar(id_: int, dados: dict, usuario_email: str) -> None:
    usuario = exigir_usuario(usuario_email)
    limpos = validar(dados)
    with erros_do_banco(), transacao() as conn:
        repo.atualizar(conn, TABELA, id_, limpos, usuario)


def excluir(id_: int, usuario_email: str) -> str:
    usuario = exigir_usuario(usuario_email)
    with erros_do_banco(), transacao() as conn:
        return repo.excluir_ou_inativar(conn, TABELA, id_, usuario)


def reativar(id_: int, usuario_email: str) -> None:
    usuario = exigir_usuario(usuario_email)
    with erros_do_banco(), transacao() as conn:
        repo.definir_ativo(conn, TABELA, id_, True, usuario)
