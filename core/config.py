"""Leitura de configuração. Segredos vêm só de .streamlit/secrets.toml (ou do painel
Secrets do Streamlit Cloud). DATABASE_URL no ambiente tem prioridade, para testes e
para o comando de migrations."""

from __future__ import annotations

import os
import tomllib
from pathlib import Path
from typing import Any

RAIZ = Path(__file__).resolve().parent.parent
ARQUIVO_SECRETS = RAIZ / ".streamlit" / "secrets.toml"

CHAVES_AUTH = ("redirect_uri", "cookie_secret", "client_id", "client_secret", "server_metadata_url")


def _secrets() -> dict[str, Any]:
    """Lê os segredos via st.secrets quando rodando no Streamlit; senão, lê o arquivo."""
    try:
        import streamlit as st
        from streamlit.runtime import exists

        if exists():
            try:
                return st.secrets.to_dict()
            except Exception:  # arquivo ausente ou inválido
                return {}
    except ImportError:
        pass
    if ARQUIVO_SECRETS.exists():
        with ARQUIVO_SECRETS.open("rb") as f:
            return tomllib.load(f)
    return {}


def database_url() -> str | None:
    url = os.environ.get("DATABASE_URL")
    if url:
        return url
    return _secrets().get("database", {}).get("url") or None


def auth_configurado() -> bool:
    auth = _secrets().get("auth", {})
    return all(auth.get(chave) for chave in CHAVES_AUTH)


def admin_emails() -> set[str]:
    emails = _secrets().get("app", {}).get("admin_emails", [])
    return {e.strip().lower() for e in emails if e and e.strip()}


def pendencias_configuracao() -> list[str]:
    """Lista o que falta configurar para o app funcionar."""
    faltando = []
    if not database_url():
        faltando.append("[database] url: connection string do Session pooler do Supabase")
    if not auth_configurado():
        faltando.append("[auth]: credenciais do OAuth do Google (" + ", ".join(CHAVES_AUTH) + ")")
    if not admin_emails():
        faltando.append("[app] admin_emails: e-mail(s) do primeiro administrador")
    return faltando
