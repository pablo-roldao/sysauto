"""Ficha de veículos (RN-08, RN-15). Mudanças de status virão de compras/preparação/vendas;
aqui o veículo só nasce 'cadastrado'."""

from __future__ import annotations

from core.db import transacao
from repositories import marcas_modelos as repo_modelos
from repositories import veiculos as repo
from services import validacoes as v
from services._comum import erros_do_banco, exigir_usuario
from services.erros import RegraNegocioError

STATUS = {
    "cadastrado": "Cadastrado",
    "em_preparacao": "Em preparação",
    "disponivel": "Disponível",
    "reservado": "Reservado",
    "vendido": "Vendido",
}
COMBUSTIVEIS = {"flex": "Flex", "gasolina": "Gasolina", "etanol": "Etanol", "diesel": "Diesel",
                "eletrico": "Elétrico", "hibrido": "Híbrido"}
CAMBIOS = {"manual": "Manual", "automatico": "Automático"}


def validar(dados: dict) -> dict:
    if not dados.get("modelo_id"):
        raise RegraNegocioError("Selecione o modelo.")
    fabricacao = v.ano_fabricacao(dados.get("ano_fabricacao"))
    return {
        "modelo_id": int(dados["modelo_id"]),
        "placa": v.placa(dados.get("placa")),
        "chassi": v.chassi(dados.get("chassi")),
        "renavam": v.renavam(dados.get("renavam")),
        "ano_fabricacao": fabricacao,
        "ano_modelo": v.ano_modelo(dados.get("ano_modelo"), fabricacao),
        "cor": v.texto_opcional(dados.get("cor")),
        "combustivel": v.opcao(dados.get("combustivel"), COMBUSTIVEIS, "Combustível", obrigatorio=False),
        "cambio": v.opcao(dados.get("cambio"), CAMBIOS, "Câmbio", obrigatorio=False),
        "km": v.km(dados.get("km")),
        "preco_venda": v.preco(dados.get("preco_venda")),
        "observacoes": v.texto_opcional(dados.get("observacoes")),
    }


def listar(busca: str | None = None, incluir_inativos: bool = False, status: str | None = None) -> list[dict]:
    with transacao() as conn:
        return repo.listar(conn, busca, incluir_inativos, status)


def obter(id_: int) -> dict | None:
    with transacao() as conn:
        return repo.obter(conn, id_)


def historico(id_: int) -> list[dict]:
    with transacao() as conn:
        return repo.historico(conn, id_)


def _exigir_modelo_ativo(conn, modelo_id: int) -> None:
    modelo = repo_modelos.obter_modelo(conn, modelo_id)
    if not modelo or not modelo["ativo"]:
        raise RegraNegocioError("Selecione um modelo ativo.")


def _criar(conn, dados: dict, usuario: str, motivo: str = "Cadastro do veículo") -> int:
    """Cria a ficha 'cadastrado' + histórico na transação recebida (usado também pela compra)."""
    limpos = validar(dados)
    _exigir_modelo_ativo(conn, limpos["modelo_id"])
    id_ = repo.inserir(conn, {**limpos, "status": "cadastrado"}, usuario)
    repo.registrar_status(conn, id_, None, "cadastrado", motivo, usuario)
    return id_


def criar(dados: dict, usuario_email: str) -> int:
    """Cria a ficha com status 'cadastrado' e a primeira linha do histórico, numa transação."""
    usuario = exigir_usuario(usuario_email)
    validar(dados)  # erros de validação antes de abrir a transação
    with erros_do_banco(), transacao() as conn:
        return _criar(conn, dados, usuario)


def editar(id_: int, dados: dict, usuario_email: str) -> None:
    usuario = exigir_usuario(usuario_email)
    limpos = validar(dados)
    with erros_do_banco(), transacao() as conn:
        atual = repo.obter(conn, id_)
        if not atual:
            raise RegraNegocioError("Veículo não encontrado.")
        if atual["status"] == "vendido":
            raise RegraNegocioError("Veículo vendido não pode ser editado.")
        if limpos["modelo_id"] != atual["modelo_id"]:
            _exigir_modelo_ativo(conn, limpos["modelo_id"])
        repo.atualizar(conn, id_, limpos, usuario)


def excluir(id_: int, usuario_email: str) -> str:
    """Só a ficha ainda 'cadastrado' e sem movimentação pode ser excluída; o resto é inativado (RN-03)."""
    usuario = exigir_usuario(usuario_email)
    with erros_do_banco(), transacao() as conn:
        atual = repo.obter(conn, id_)
        if not atual:
            raise RegraNegocioError("Veículo não encontrado.")
        if atual["status"] != "cadastrado":
            repo.definir_ativo(conn, id_, False, usuario)
            return "inativado"
        return repo.excluir_ou_inativar(conn, id_, usuario)


def reativar(id_: int, usuario_email: str) -> None:
    usuario = exigir_usuario(usuario_email)
    with erros_do_banco(), transacao() as conn:
        repo.definir_ativo(conn, id_, True, usuario)
