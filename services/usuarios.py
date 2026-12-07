"""Usuários autorizados e administração de acesso (RN-29, RN-30)."""

from __future__ import annotations

import psycopg

from core.config import admin_emails
from core.db import transacao
from repositories import cadastros
from repositories import usuarios as repo
from services import validacoes as v
from services._comum import erros_do_banco, exigir_usuario
from services.erros import RegraNegocioError

PERFIS = {"admin": "Administrador", "vendedor": "Vendedor", "financeiro": "Financeiro", "preparacao": "Preparação"}
TABELA = "usuarios"


def autorizar(email: str, nome: str | None, admins: set[str] | None = None) -> dict | None:
    """Devolve o usuário ativo correspondente ao e-mail do Google, ou None se barrado.
    No primeiro login de um e-mail listado em [app] admin_emails, cria o admin."""
    email = (email or "").strip().lower()
    if not email:
        return None
    admins = admin_emails() if admins is None else admins
    with transacao() as conn:
        usuario = repo.usuario_por_email(conn, email)
        if usuario is None and email in admins:
            cadastros.inserir(conn, TABELA, {"email": email, "nome": nome or email, "perfil": "admin"}, email)
            usuario = repo.usuario_por_email(conn, email)
    if usuario is None or not usuario["ativo"]:
        return None
    return usuario


def validar(dados: dict) -> dict:
    email = v.email(dados.get("email"))
    if not email:
        raise RegraNegocioError("E-mail é obrigatório.")
    return {
        "email": email,
        "nome": v.texto_obrigatorio(dados.get("nome"), "Nome"),
        "perfil": v.opcao(dados.get("perfil"), PERFIS, "Perfil"),
    }


def _exigir_admin(conn: psycopg.Connection, usuario_email: str) -> dict:
    """Relê do banco quem está operando: a regra não depende só do menu."""
    email = exigir_usuario(usuario_email)
    operador = repo.usuario_por_email(conn, email)
    if operador is None or not operador["ativo"] or operador["perfil"] != "admin":
        raise RegraNegocioError("Apenas administradores podem gerenciar usuários.")
    return operador


def _garantir_outro_admin(conn: psycopg.Connection, id_: int) -> None:
    if not [a for a in repo.travar_admins_ativos(conn) if a != id_]:
        raise RegraNegocioError("O sistema precisa de pelo menos um administrador ativo.")


def _obter(conn: psycopg.Connection, id_: int) -> dict:
    usuario = cadastros.obter(conn, TABELA, id_)
    if usuario is None:
        raise RegraNegocioError("Usuário não encontrado.")
    return usuario


def listar(busca: str | None = None, incluir_inativos: bool = False) -> list[dict]:
    with transacao() as conn:
        return cadastros.listar(conn, TABELA, busca, incluir_inativos)


def criar(dados: dict, usuario_email: str) -> int:
    dados = validar(dados)
    with erros_do_banco(), transacao() as conn:
        operador = _exigir_admin(conn, usuario_email)
        return cadastros.inserir(conn, TABELA, dados, operador["email"])


def editar(id_: int, dados: dict, usuario_email: str) -> None:
    dados = validar(dados)
    with erros_do_banco(), transacao() as conn:
        operador = _exigir_admin(conn, usuario_email)
        atual = _obter(conn, id_)
        if atual["perfil"] != dados["perfil"]:
            if atual["id"] == operador["id"]:
                raise RegraNegocioError("Você não pode alterar o próprio perfil.")
            if atual["perfil"] == "admin" and atual["ativo"]:
                _garantir_outro_admin(conn, id_)
        if atual["id"] == operador["id"] and dados["email"] != atual["email"]:
            raise RegraNegocioError("Você não pode alterar o próprio e-mail.")
        cadastros.atualizar(conn, TABELA, id_, dados, operador["email"])


def inativar(id_: int, usuario_email: str) -> None:
    with erros_do_banco(), transacao() as conn:
        operador = _exigir_admin(conn, usuario_email)
        atual = _obter(conn, id_)
        if atual["id"] == operador["id"]:
            raise RegraNegocioError("Você não pode inativar o próprio usuário.")
        if atual["perfil"] == "admin" and atual["ativo"]:
            _garantir_outro_admin(conn, id_)
        cadastros.definir_ativo(conn, TABELA, id_, False, operador["email"])


def reativar(id_: int, usuario_email: str) -> None:
    with erros_do_banco(), transacao() as conn:
        operador = _exigir_admin(conn, usuario_email)
        _obter(conn, id_)
        cadastros.definir_ativo(conn, TABELA, id_, True, operador["email"])
