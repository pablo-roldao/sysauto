"""Sobe um PostgreSQL temporário (pgserver), aplica as migrations e limpa as tabelas
entre os testes. Nunca toca o banco do Supabase."""

from __future__ import annotations

import os
import tempfile

import psycopg
import pytest

pgserver = pytest.importorskip("pgserver", reason="pgserver não instalado (pip install -r requirements-dev.txt)")

USUARIO = "teste@sysauto.dev"


@pytest.fixture(scope="session")
def banco_url():
    pasta = tempfile.mkdtemp(prefix="sysauto-pg-")
    servidor = pgserver.get_server(pasta, cleanup_mode="delete")
    url = servidor.get_uri()
    anterior = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = url

    from core.migrate import migrar

    migrar(url, saida=lambda _: None)
    yield url

    from core.db import fechar_pools

    fechar_pools()
    if anterior is None:
        os.environ.pop("DATABASE_URL", None)
    else:
        os.environ["DATABASE_URL"] = anterior
    servidor.cleanup()


@pytest.fixture(autouse=True)
def limpar(banco_url):
    with psycopg.connect(banco_url, autocommit=True) as conn:
        tabelas = [r[0] for r in conn.execute(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'public' AND tablename <> 'schema_migrations'"
        )]
        if tabelas:
            conn.execute("TRUNCATE " + ", ".join(tabelas) + " RESTART IDENTITY CASCADE")
    yield


@pytest.fixture
def conn(banco_url):
    with psycopg.connect(banco_url, autocommit=True, row_factory=psycopg.rows.dict_row) as c:
        yield c
