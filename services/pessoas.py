"""Clientes, fornecedores e vendedores (RN-01, RN-02, RN-03, RN-22)."""

from __future__ import annotations

from core.db import transacao
from repositories import cadastros as repo
from services import validacoes as v
from services._comum import erros_do_banco, exigir_usuario
from services.erros import RegraNegocioError

TIPOS_FORNECEDOR = {
    "vendedor_particular": "Vendedor particular",
    "oficina": "Oficina mecânica",
    "estetica": "Estética / funilaria",
    "despachante": "Despachante",
    "financeira": "Financeira / banco",
    "acessorios": "Fornecedor de acessórios",
}


def _contato(dados: dict) -> dict:
    return {
        "telefone": v.texto_opcional(dados.get("telefone")),
        "email": v.email(dados.get("email")),
        "cidade": v.texto_opcional(dados.get("cidade")),
        "uf": v.uf(dados.get("uf")),
    }


def validar_cliente(dados: dict) -> dict:
    tipo = v.tipo_pessoa(dados.get("tipo_pessoa"))
    return {
        "tipo_pessoa": tipo,
        "nome": v.texto_obrigatorio(dados.get("nome"), "Nome"),
        "documento": v.documento(tipo, dados.get("documento")),
        **_contato(dados),
    }


def validar_fornecedor(dados: dict) -> dict:
    tipo = v.tipo_pessoa(dados.get("tipo_pessoa"))
    categoria = v.opcao(dados.get("tipo"), TIPOS_FORNECEDOR, "Tipo de fornecedor")
    if categoria == "vendedor_particular" and tipo != "PF":
        raise RegraNegocioError("Vendedor particular deve ser pessoa física (CPF).")
    return {
        "tipo": categoria,
        "tipo_pessoa": tipo,
        "nome": v.texto_obrigatorio(dados.get("nome"), "Nome"),
        "documento": v.documento(tipo, dados.get("documento")),
        "chave_pix": v.texto_opcional(dados.get("chave_pix")),
        **_contato(dados),
    }


def validar_vendedor(dados: dict) -> dict:
    return {
        "nome": v.texto_obrigatorio(dados.get("nome"), "Nome"),
        "cpf": v.cpf(dados.get("cpf")),
        "telefone": v.texto_opcional(dados.get("telefone")),
        "email": v.email(dados.get("email")),
    }


VALIDADORES = {"clientes": validar_cliente, "fornecedores": validar_fornecedor, "vendedores": validar_vendedor}


def _validador(tabela: str):
    if tabela not in VALIDADORES:
        raise ValueError(f"cadastro desconhecido: {tabela}")
    return VALIDADORES[tabela]


def listar(tabela: str, busca: str | None = None, incluir_inativos: bool = False, tipo: str | None = None) -> list[dict]:
    _validador(tabela)
    filtros = {"tipo": tipo} if tipo and tabela == "fornecedores" else None
    with transacao() as conn:
        return repo.listar(conn, tabela, busca, incluir_inativos, filtros)


def obter(tabela: str, id_: int) -> dict | None:
    _validador(tabela)
    with transacao() as conn:
        return repo.obter(conn, tabela, id_)


def criar(tabela: str, dados: dict, usuario_email: str) -> int:
    usuario = exigir_usuario(usuario_email)
    limpos = _validador(tabela)(dados)
    with erros_do_banco(), transacao() as conn:
        return repo.inserir(conn, tabela, limpos, usuario)


def editar(tabela: str, id_: int, dados: dict, usuario_email: str) -> None:
    usuario = exigir_usuario(usuario_email)
    limpos = _validador(tabela)(dados)
    with erros_do_banco(), transacao() as conn:
        repo.atualizar(conn, tabela, id_, limpos, usuario)


def excluir(tabela: str, id_: int, usuario_email: str) -> str:
    """Exclui se não houver movimentação; senão inativa (RN-03). Retorna o que fez."""
    usuario = exigir_usuario(usuario_email)
    _validador(tabela)
    with erros_do_banco(), transacao() as conn:
        return repo.excluir_ou_inativar(conn, tabela, id_, usuario)


def reativar(tabela: str, id_: int, usuario_email: str) -> None:
    usuario = exigir_usuario(usuario_email)
    _validador(tabela)
    with erros_do_banco(), transacao() as conn:
        repo.definir_ativo(conn, tabela, id_, True, usuario)
