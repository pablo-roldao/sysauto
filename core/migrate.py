"""Aplica as migrations de db/migrations/ em ordem.

    python -m core.migrate            # aplica as pendentes
    python -m core.migrate --status   # lista aplicadas e pendentes

Cada arquivo roda numa transação própria e é registrado em schema_migrations.
Nunca edite uma migration já aplicada: crie a próxima (002_..., 003_...).
"""

from __future__ import annotations

import sys
from pathlib import Path

import psycopg

from core.config import database_url

PASTA = Path(__file__).resolve().parent.parent / "db" / "migrations"


def arquivos() -> list[Path]:
    return sorted(PASTA.glob("[0-9][0-9][0-9]_*.sql"))


def aplicadas(conn: psycopg.Connection) -> set[str]:
    conn.execute(
        """CREATE TABLE IF NOT EXISTS schema_migrations (
               versao     text PRIMARY KEY,
               aplicada_em timestamptz NOT NULL DEFAULT now()
           )"""
    )
    return {linha[0] for linha in conn.execute("SELECT versao FROM schema_migrations")}


def migrar(url: str | None = None, saida=print) -> list[str]:
    url = url or database_url()
    if not url:
        raise SystemExit("Banco não configurado: defina DATABASE_URL ou [database] url no secrets.toml.")
    novas = []
    with psycopg.connect(url, autocommit=True, prepare_threshold=None) as conn:
        feitas = aplicadas(conn)
        for arq in arquivos():
            if arq.name in feitas:
                continue
            with conn.transaction():
                conn.execute(arq.read_text(encoding="utf-8"))
                conn.execute("INSERT INTO schema_migrations (versao) VALUES (%s)", (arq.name,))
            saida(f"aplicada: {arq.name}")
            novas.append(arq.name)
    if not novas:
        saida("nenhuma migration pendente")
    return novas


def status(url: str | None = None) -> None:
    url = url or database_url()
    with psycopg.connect(url, autocommit=True) as conn:
        feitas = aplicadas(conn)
    for arq in arquivos():
        print(("[x] " if arq.name in feitas else "[ ] ") + arq.name)


if __name__ == "__main__":
    if "--status" in sys.argv:
        status()
    else:
        migrar()
