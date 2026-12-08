"""Acessa o banco para que o Supabase (plano gratuito) não pause o projeto por inatividade.

    python -m core.manter_ativo

Roda todo dia pelo GitHub Actions (.github/workflows/manter-banco-ativo.yml), com a
connection string no segredo DATABASE_URL do repositório. Só lê: faz consultas em
tabelas do ERP numa transação somente leitura e não grava nada.

A saída nunca mostra a URL, o host ou a mensagem de erro do driver (que pode conter
host e usuário): em caso de falha imprime só o tipo do erro e sai com código 1.
"""

from __future__ import annotations

import sys

import psycopg

from core.config import database_url

TABELAS = ("usuarios", "veiculos", "vendas", "movimentacoes_financeiras")


def verificar(url: str) -> dict:
    """Consulta o horário do servidor e o total de linhas de algumas tabelas do ERP."""
    with psycopg.connect(url, connect_timeout=15) as conn:
        conn.execute("SET TRANSACTION READ ONLY")
        resultado = {"agora": conn.execute("SELECT now()").fetchone()[0]}
        for tabela in TABELAS:  # nomes fixos, nunca vindos de fora
            resultado[tabela] = conn.execute(f"SELECT count(*) FROM {tabela}").fetchone()[0]
    return resultado


def main() -> int:
    url = database_url()
    if not url:
        raise SystemExit("Banco não configurado: defina DATABASE_URL.")
    try:
        resultado = verificar(url)
    except Exception as erro:  # a mensagem pode conter host/usuário: mostra só o tipo
        print(f"Falha ao acessar o banco: {type(erro).__module__}.{type(erro).__name__}", file=sys.stderr)
        return 1
    contagens = ", ".join(f"{t}={resultado[t]}" for t in TABELAS)
    print(f"Banco ativo em {resultado['agora']:%Y-%m-%d %H:%M:%S %Z}: {contagens}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
