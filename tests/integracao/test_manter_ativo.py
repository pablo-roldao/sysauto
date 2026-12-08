"""Rotina que mantém o banco do Supabase ativo (core/manter_ativo.py)."""

from __future__ import annotations

from core import manter_ativo


def test_verificar_le_as_tabelas_do_erp(banco_url):
    resultado = manter_ativo.verificar(banco_url)
    assert resultado["agora"] is not None
    for tabela in manter_ativo.TABELAS:
        assert isinstance(resultado[tabela], int)


def test_main_imprime_contagens(banco_url, monkeypatch, capsys):
    monkeypatch.setenv("DATABASE_URL", banco_url)
    assert manter_ativo.main() == 0
    saida = capsys.readouterr().out
    assert saida.startswith("Banco ativo em ")
    assert "veiculos=" in saida
    assert banco_url not in saida


def test_falha_nao_expoe_url_nem_senha(monkeypatch, capsys):
    url = "postgresql://usuario_falso:senha-secreta-123@127.0.0.1:1/banco?connect_timeout=2"
    monkeypatch.setenv("DATABASE_URL", url)
    assert manter_ativo.main() == 1
    capturado = capsys.readouterr()
    saida = capturado.out + capturado.err
    assert "Falha ao acessar o banco" in saida
    for trecho in ("senha-secreta-123", "usuario_falso", "127.0.0.1", url):
        assert trecho not in saida
