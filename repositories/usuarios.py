"""SQL de usuários autorizados (RN-29, RN-30)."""

from __future__ import annotations

import psycopg


def usuario_por_email(conn: psycopg.Connection, email: str) -> dict | None:
    return conn.execute("SELECT * FROM usuarios WHERE email = %s", (email.lower(),)).fetchone()


def travar_admins_ativos(conn: psycopg.Connection) -> list[int]:
    """IDs dos admins ativos, com as linhas travadas até o fim da transação: dois admins
    alterando perfis ao mesmo tempo não conseguem zerar os administradores."""
    linhas = conn.execute(
        "SELECT id FROM usuarios WHERE perfil = 'admin' AND ativo ORDER BY id FOR UPDATE"
    ).fetchall()
    return [r["id"] for r in linhas]
