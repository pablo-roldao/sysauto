"""Regras de arquitetura conferidas no código-fonte:
- títulos e movimentações financeiras só nascem pelos services (SQL só no repository do
  financeiro, e as funções de inserção só chamadas por services/financeiro.py);
- páginas nunca acessam o banco direto (separação de camadas)."""

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
CODIGO = [p for pasta in ("pages", "services", "repositories", "core", "scripts")
          for p in (RAIZ / pasta).rglob("*.py")] + [RAIZ / "app.py"]


def _arquivos_com(padrao: str) -> set[str]:
    regex = re.compile(padrao, re.IGNORECASE | re.MULTILINE)
    return {str(p.relative_to(RAIZ)) for p in CODIGO if regex.search(p.read_text(encoding="utf-8"))}


def test_sql_de_titulos_so_no_repository_do_financeiro():
    assert _arquivos_com(r"INSERT\s+INTO\s+(contas_pagar|contas_receber|movimentacoes_financeiras|baixas)\b") <= {
        "repositories/financeiro.py"}
    # inserção genérica (_base.inserir) com o nome da tabela também só no repository do financeiro
    assert _arquivos_com(r"inserir\(\s*conn\s*,\s*\"(contas_pagar|contas_receber|baixas)\"") <= {
        "repositories/financeiro.py"}


def test_insercao_de_titulos_so_pelo_service_financeiro():
    chamadas = _arquivos_com(r"\b(inserir_conta_pagar|inserir_conta_receber|inserir_movimentacao|inserir_baixa)\(")
    assert chamadas == {"repositories/financeiro.py", "services/financeiro.py"}


def test_paginas_nao_acessam_o_banco():
    paginas = {str(p.relative_to(RAIZ)) for p in (RAIZ / "pages").rglob("*.py")} | {"app.py"}
    proibidos = _arquivos_com(r"^\s*(from|import)\s+(repositories|core\.db|psycopg)\b") & paginas
    assert proibidos == set()
