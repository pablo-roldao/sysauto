"""Autorização de acesso (RN-29, RN-30)."""

from __future__ import annotations

from core.config import admin_emails
from core.db import transacao
from repositories import cadastros as repo

PERFIS = {"admin": "Administrador", "vendedor": "Vendedor", "financeiro": "Financeiro", "preparacao": "Preparação"}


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
            repo.inserir(conn, "usuarios", {"email": email, "nome": nome or email, "perfil": "admin"}, email)
            usuario = repo.usuario_por_email(conn, email)
    if usuario is None or not usuario["ativo"]:
        return None
    return usuario
