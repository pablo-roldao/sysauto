"""Utilidades compartilhadas pelos services."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date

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
    "contas_financeiras_nome_uk": "Já existe uma conta financeira com este nome.",
    "compras_veiculo_vivo_uk": "Este veículo já está em outra compra em rascunho ou aprovada.",
    "compra_itens_acessorio_uk": "O mesmo acessório aparece mais de uma vez nos itens.",
    "venda_itens_veiculo_uk": "O mesmo veículo aparece mais de uma vez na venda.",
    "venda_itens_acessorio_uk": "O mesmo acessório aparece mais de uma vez na venda.",
}

# restrições cuja mensagem do banco já é escrita para o usuário (triggers)
MENSAGEM_DO_BANCO = {"estoque_saldo_nao_negativo"}


@contextmanager
def erros_do_banco() -> Iterator[None]:
    """Converte violações de restrição do banco em RegraNegocioError legível."""
    try:
        yield
    except psycopg.errors.UniqueViolation as e:
        nome = e.diag.constraint_name or ""
        raise RegraNegocioError(MENSAGENS_UNICIDADE.get(nome, "Registro duplicado.")) from e
    except psycopg.errors.CheckViolation as e:
        if e.diag.constraint_name in MENSAGEM_DO_BANCO:
            raise RegraNegocioError(e.diag.message_primary) from e
        raise RegraNegocioError(f"Dados inválidos (restrição {e.diag.constraint_name}).") from e
    except psycopg.errors.RestrictViolation as e:  # trigger de imutabilidade
        raise RegraNegocioError(e.diag.message_primary or "Registro imutável.") from e
    except psycopg.errors.ForeignKeyViolation as e:
        raise RegraNegocioError("Registro relacionado não encontrado ou em uso.") from e
    except LookupError as e:
        raise RegraNegocioError("Registro não encontrado.") from e


def exigir_usuario(usuario_email: str | None) -> str:
    """Regra inviolável: toda operação registra o usuário."""
    if not usuario_email or "@" not in usuario_email:
        raise RegraNegocioError("Usuário da operação não identificado.")
    return usuario_email.lower()


def data_operacao(valor: date | str | None, minima: date | None = None) -> date:
    """Data de negócio (RN-32): padrão hoje, nunca no futuro nem antes de `minima`."""
    if valor in (None, ""):
        dia = date.today()
    elif isinstance(valor, date):
        dia = valor
    else:
        try:
            dia = date.fromisoformat(str(valor))
        except ValueError:
            raise RegraNegocioError("Data da operação inválida.") from None
    if dia > date.today():
        raise RegraNegocioError("A data da operação não pode estar no futuro.")
    if minima and dia < minima:
        raise RegraNegocioError(f"A data da operação não pode ser anterior a {minima:%d/%m/%Y}.")
    return dia


# ---------------------------------------------------------------- linhas de formulário (data_editor)


def linha_vazia(linha: dict) -> bool:
    return all(valor in (None, "") for valor in linha.values())


def inteiro(valor, campo: str, minimo: int = 1) -> int:
    try:
        numero = int(valor)
    except (TypeError, ValueError):
        raise RegraNegocioError(f"{campo} deve ser um número inteiro.") from None
    if numero < minimo:
        raise RegraNegocioError(f"{campo} deve ser pelo menos {minimo}.")
    return numero


def data_opcional(valor, campo: str) -> date | None:
    if valor in (None, ""):
        return None
    if isinstance(valor, date):
        return valor
    try:
        return date.fromisoformat(str(valor)[:10])
    except ValueError:
        raise RegraNegocioError(f"{campo} inválida.") from None
