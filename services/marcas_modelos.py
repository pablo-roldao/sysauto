from __future__ import annotations

from core.db import transacao
from repositories import _base
from repositories import marcas_modelos as repo
from services import validacoes as v
from services._comum import erros_do_banco, exigir_usuario
from services.erros import RegraNegocioError


def listar_marcas(busca: str | None = None, incluir_inativos: bool = False) -> list[dict]:
    with transacao() as conn:
        return repo.listar_marcas(conn, busca, incluir_inativos)


def listar_modelos(marca_id: int | None = None, busca: str | None = None, incluir_inativos: bool = False) -> list[dict]:
    with transacao() as conn:
        return repo.listar_modelos(conn, marca_id, busca, incluir_inativos)


def criar_marca(nome: str, usuario_email: str) -> int:
    usuario = exigir_usuario(usuario_email)
    dados = {"nome": v.texto_obrigatorio(nome, "Nome da marca")}
    with erros_do_banco(), transacao() as conn:
        return repo.inserir_marca(conn, dados, usuario)


def editar_marca(id_: int, nome: str, usuario_email: str) -> None:
    usuario = exigir_usuario(usuario_email)
    dados = {"nome": v.texto_obrigatorio(nome, "Nome da marca")}
    with erros_do_banco(), transacao() as conn:
        repo.atualizar_marca(conn, id_, dados, usuario)


def criar_modelo(marca_id: int, nome: str, usuario_email: str) -> int:
    usuario = exigir_usuario(usuario_email)
    dados = {"marca_id": marca_id, "nome": v.texto_obrigatorio(nome, "Nome do modelo")}
    with erros_do_banco(), transacao() as conn:
        marca = repo.obter_marca(conn, marca_id)
        if not marca or not marca["ativo"]:
            raise RegraNegocioError("Selecione uma marca ativa.")
        return repo.inserir_modelo(conn, dados, usuario)


def editar_modelo(id_: int, nome: str, usuario_email: str) -> None:
    usuario = exigir_usuario(usuario_email)
    dados = {"nome": v.texto_obrigatorio(nome, "Nome do modelo")}
    with erros_do_banco(), transacao() as conn:
        repo.atualizar_modelo(conn, id_, dados, usuario)


def excluir(tabela: str, id_: int, usuario_email: str) -> str:
    """tabela: 'marcas' ou 'modelos'. Marca com modelos / modelo com veículos é inativado (RN-03)."""
    if tabela not in ("marcas", "modelos"):
        raise ValueError(tabela)
    usuario = exigir_usuario(usuario_email)
    with erros_do_banco(), transacao() as conn:
        return _base.excluir_ou_inativar(conn, tabela, id_, usuario)


def reativar(tabela: str, id_: int, usuario_email: str) -> None:
    if tabela not in ("marcas", "modelos"):
        raise ValueError(tabela)
    usuario = exigir_usuario(usuario_email)
    with erros_do_banco(), transacao() as conn:
        if tabela == "modelos":
            modelo = repo.obter_modelo(conn, id_)
            marca = modelo and repo.obter_marca(conn, modelo["marca_id"])
            if marca and not marca["ativo"]:
                raise RegraNegocioError("Reative a marca antes de reativar o modelo.")
        _base.definir_ativo(conn, tabela, id_, True, usuario)
