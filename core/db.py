"""Conexão com o PostgreSQL (Supabase, Session pooler porta 5432).

Uso, sempre a partir de services/:

    with transacao() as conn:
        repo.inserir(conn, ...)
        outro_repo.atualizar(conn, ...)

Tudo dentro do bloco é uma única transação: commit ao sair, rollback em exceção.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from threading import Lock

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from core.config import database_url


class BancoNaoConfiguradoError(RuntimeError):
    pass


def _criar_pool(url: str) -> ConnectionPool:
    return ConnectionPool(
        conninfo=url,
        min_size=1,
        max_size=4,  # o pooler do plano gratuito limita conexões por cliente
        timeout=15,
        check=ConnectionPool.check_connection,  # descarta conexão derrubada pelo pooler
        kwargs={
            "row_factory": dict_row,
            # sem prepared statements: obrigatório se um dia usar o transaction mode (6543)
            "prepare_threshold": None,
        },
        open=True,
    )


_pools: dict[str, ConnectionPool] = {}
_lock = Lock()


def get_pool() -> ConnectionPool:
    """Um pool por URL, criado uma vez por processo (sobrevive aos reruns do Streamlit)."""
    url = database_url()
    if not url:
        raise BancoNaoConfiguradoError("Banco de dados não configurado ([database] url).")
    with _lock:
        if url not in _pools:
            _pools[url] = _criar_pool(url)
        return _pools[url]


@contextmanager
def transacao() -> Iterator[psycopg.Connection]:
    with get_pool().connection() as conn:
        with conn.transaction():
            yield conn


def fechar_pools() -> None:
    """Encerra todas as conexões (usado nos testes)."""
    for pool in _pools.values():
        pool.close()
    _pools.clear()
