"""Utilidades compartilhadas pelos services."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

import psycopg

from services.erros import RegraNegocioError

# nome da constraint/índice -> mensagem para o usuário
MENSAGENS_UNICIDADE = {
    "usuarios_email_key": "Já existe um usuário com este e-mail.",
    "clientes_documento_key": "Já existe um cliente com este CPF/CNPJ.",
    "fornecedores_documento_key": "Já existe um fornecedor com este CPF/CNPJ.",
    "vendedores_cpf_key": "Já existe um vendedor com este CPF.",
    "marcas_nome_uk": "Já existe uma marca com este nome.",
    "modelos_marca_nome_uk": "Esta marca já tem um modelo com este nome.",
    "veiculos_placa_uk": "Já existe um veículo em estoque/cadastro com esta placa.",
    "veiculos_chassi_uk": "Já existe um veículo em estoque/cadastro com este chassi.",
    "acessorios_codigo_uk": "Já existe um acessório com este código.",
}


@contextmanager
def erros_do_banco() -> Iterator[None]:
    """Converte violações de restrição do banco em RegraNegocioError legível."""
    try:
        yield
    except psycopg.errors.UniqueViolation as e:
        nome = e.diag.constraint_name or ""
        raise RegraNegocioError(MENSAGENS_UNICIDADE.get(nome, "Registro duplicado.")) from e
    except psycopg.errors.CheckViolation as e:
        raise RegraNegocioError(f"Dados inválidos (restrição {e.diag.constraint_name}).") from e
    except psycopg.errors.ForeignKeyViolation as e:
        raise RegraNegocioError("Registro relacionado não encontrado ou em uso.") from e
    except LookupError as e:
        raise RegraNegocioError("Registro não encontrado.") from e


def exigir_usuario(usuario_email: str | None) -> str:
    """Regra inviolável: toda operação registra o usuário."""
    if not usuario_email or "@" not in usuario_email:
        raise RegraNegocioError("Usuário da operação não identificado.")
    return usuario_email.lower()
