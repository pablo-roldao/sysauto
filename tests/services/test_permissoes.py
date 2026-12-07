"""Acesso por perfil (RN-30)."""

import pytest

from services.permissoes import MATRIZ, paginas_visiveis, pode_editar
from services.usuarios import PERFIS


@pytest.mark.parametrize("perfil", list(PERFIS) + [None, "desconhecido"])
def test_todos_veem_o_inicio(perfil):
    assert "inicio" in paginas_visiveis(perfil)


def test_so_admin_ve_usuarios():
    assert [p for p in PERFIS if "usuarios" in paginas_visiveis(p)] == ["admin"]


def test_admin_edita_tudo():
    assert paginas_visiveis("admin") == set(MATRIZ)
    assert all(pode_editar("admin", pagina) for pagina in MATRIZ)


def test_vendedor():
    assert paginas_visiveis("vendedor") == {"inicio", "clientes", "vendas", "veiculos", "acessorios"}
    assert pode_editar("vendedor", "clientes") and pode_editar("vendedor", "vendas")
    assert not pode_editar("vendedor", "veiculos") and not pode_editar("vendedor", "acessorios")


def test_financeiro():
    assert paginas_visiveis("financeiro") == {"inicio", "fornecedores", "veiculos", "acessorios",
                                              "compras", "contas_financeiras", "contas_pagar", "contas_receber",
                                              "despesas", "fluxo_caixa"}
    assert pode_editar("financeiro", "compras") and pode_editar("financeiro", "fornecedores")
    assert not pode_editar("financeiro", "veiculos")


def test_preparacao():
    assert paginas_visiveis("preparacao") == {"inicio", "fornecedores", "veiculos", "acessorios", "preparacao"}
    assert pode_editar("preparacao", "preparacao")
    assert not pode_editar("preparacao", "acessorios")


def test_perfil_desconhecido_ve_so_inicio():
    assert paginas_visiveis("hacker") == {"inicio"}
    assert not pode_editar("hacker", "clientes")
    assert not pode_editar("admin", "pagina_inexistente")


def test_matriz_so_usa_perfis_validos():
    for acessos in MATRIZ.values():
        assert set(acessos) <= set(PERFIS)
        assert set(acessos.values()) <= {"E", "C"}
