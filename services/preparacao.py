"""Operacional: preparação do veículo para venda (RN-09 a 14).

Serviço por veículo em_preparacao (a_fazer → em_andamento → concluido | cancelado);
concluir com prestador e valor > 0 gera conta a pagar na mesma transação. Peça do estoque
aplicada no veículo sai do livro-razão a custo médio e soma no custo total (view)."""

from __future__ import annotations

from datetime import date

import psycopg

from core.db import transacao
from repositories import cadastros
from repositories import estoque as repo_estoque
from repositories import financeiro as repo_financeiro
from repositories import preparacao as repo
from repositories import veiculos as repo_veiculos
from services import estoque, financeiro
from services import validacoes as v
from services._comum import data_opcional, data_operacao, erros_do_banco, exigir_usuario, inteiro
from services.erros import RegraNegocioError

CATEGORIAS = {"mecanica": "Mecânica", "funilaria": "Funilaria", "estetica": "Estética", "eletrica": "Elétrica",
              "documentacao": "Documentação"}
STATUS = {"a_fazer": "A fazer", "em_andamento": "Em andamento", "concluido": "Concluído", "cancelado": "Cancelado"}
ABERTOS = ("a_fazer", "em_andamento")
TIPOS_PRESTADOR = ("oficina", "estetica", "despachante")


def validar_servico(dados: dict) -> dict:
    valor = v.dinheiro(dados.get("valor") if dados.get("valor") not in (None, "") else "0")
    if valor < 0:
        raise RegraNegocioError("O valor do serviço não pode ser negativo.")
    return {
        "categoria": v.opcao(dados.get("categoria"), CATEGORIAS, "Categoria"),
        "descricao": v.texto_obrigatorio(dados.get("descricao"), "Descrição"),
        "valor": valor,
        "fornecedor_id": int(dados["fornecedor_id"]) if dados.get("fornecedor_id") else None,
        "vencimento": data_opcional(dados.get("vencimento"), "Vencimento"),
    }


# ---------------------------------------------------------------- consultas


def veiculos(status: str | None = None, busca: str | None = None) -> list[dict]:
    with transacao() as conn:
        return repo.veiculos_em_preparacao(conn, status, busca)


def detalhe(veiculo_id: int) -> dict:
    with transacao() as conn:
        veiculo = repo_veiculos.obter(conn, veiculo_id)
        if veiculo is None:
            raise RegraNegocioError("Veículo não encontrado.")
        servicos = repo.listar_servicos(conn, veiculo_id)
        return {
            "veiculo": veiculo,
            "servicos": servicos,
            "pecas": repo.listar_pecas(conn, veiculo_id),
            "historico_servicos": repo.historico_servicos(conn, veiculo_id),
            "historico_veiculo": repo_veiculos.historico(conn, veiculo_id),
            "contas_pagar": repo_financeiro.contas_pagar_dos_documentos(
                conn, [("servico_preparacao", s["id"]) for s in servicos]),
        }


def opcoes() -> dict:
    with transacao() as conn:
        prestadores = [f for f in cadastros.listar(conn, "fornecedores") if f["tipo"] in TIPOS_PRESTADOR]
        acessorios = [a for a in repo_estoque.listar_acessorios(conn, None, False) if a["saldo"] > 0]
        return {"prestadores": prestadores, "acessorios": acessorios}


# ---------------------------------------------------------------- uso interno


def _tem_preparacao(conn: psycopg.Connection, veiculo_id: int) -> bool:
    """Há serviço não cancelado ou peça aplicada (usado por Compras e Vendas para bloquear estornos)."""
    return repo.tem_preparacao(conn, veiculo_id)


def _exigir_em_preparacao(conn: psycopg.Connection, veiculo_id: int) -> dict:
    veiculo = repo_veiculos.travar(conn, veiculo_id)
    if veiculo is None or not veiculo["ativo"]:
        raise RegraNegocioError("Veículo não encontrado ou inativo.")
    if veiculo["status"] != "em_preparacao":
        raise RegraNegocioError("Serviços e peças só podem ser lançados em veículo 'Em preparação'.")
    return veiculo


def _data_minima(conn: psycopg.Connection, veiculo_id: int) -> date | None:
    return repo_estoque.estoque_veiculo(conn, veiculo_id)["data_entrada"]


def _exigir_prestador(conn: psycopg.Connection, fornecedor_id: int | None) -> dict | None:
    if fornecedor_id is None:
        return None
    prestador = cadastros.obter(conn, "fornecedores", fornecedor_id)
    if prestador is None or not prestador["ativo"] or prestador["tipo"] not in TIPOS_PRESTADOR:
        raise RegraNegocioError("O prestador precisa ser um fornecedor ativo do tipo oficina, estética ou despachante.")
    return prestador


def _travar_servico(conn: psycopg.Connection, id_: int, permitidos: tuple[str, ...], acao: str) -> dict:
    servico = repo.travar_servico(conn, id_)
    if servico is None:
        raise RegraNegocioError("Serviço não encontrado.")
    if servico["status"] not in permitidos:
        raise RegraNegocioError(f"Não é possível {acao} um serviço com status {STATUS[servico['status']]}.")
    return servico


# ---------------------------------------------------------------- serviços


def salvar_servico(id_: int | None, dados: dict, usuario_email: str) -> int:
    """Cria (veículo em_preparacao) ou edita um serviço ainda não concluído. Com
    `ja_concluido`, o serviço novo é registrado já feito: passa por a fazer, em andamento e
    concluído na mesma data e, com prestador e valor, gera a conta a pagar (RN-11)."""
    usuario = exigir_usuario(usuario_email)
    campos = validar_servico(dados)
    with erros_do_banco(), transacao() as conn:
        if id_ is None:
            if not dados.get("veiculo_id"):
                raise RegraNegocioError("Escolha o veículo.")
            veiculo_id = int(dados["veiculo_id"])
            _exigir_em_preparacao(conn, veiculo_id)
            _exigir_prestador(conn, campos["fornecedor_id"])
            dia = data_operacao(dados.get("data_operacao"), minima=_data_minima(conn, veiculo_id))
            id_ = repo.inserir_servico(conn, {**campos, "veiculo_id": veiculo_id, "data_operacao": dia}, usuario)
            repo.mudar_status_servico(conn, id_, None, "a_fazer", "Serviço registrado", dia, usuario)
            if dados.get("ja_concluido"):
                repo.mudar_status_servico(conn, id_, "a_fazer", "em_andamento", None, dia, usuario)
                _concluir(conn, id_, usuario, dia, campos["vencimento"])
        else:
            servico = _travar_servico(conn, id_, ABERTOS, "editar")
            _exigir_em_preparacao(conn, servico["veiculo_id"])
            _exigir_prestador(conn, campos["fornecedor_id"])
            repo.atualizar_servico(conn, id_, campos, usuario)
        return id_


def iniciar(id_: int, usuario_email: str, data: date | str | None = None) -> None:
    usuario = exigir_usuario(usuario_email)
    with erros_do_banco(), transacao() as conn:
        servico = _travar_servico(conn, id_, ("a_fazer",), "iniciar")
        _exigir_em_preparacao(conn, servico["veiculo_id"])
        dia = data_operacao(data, minima=servico["data_operacao"])
        repo.mudar_status_servico(conn, id_, "a_fazer", "em_andamento", None, dia, usuario)


def concluir(id_: int, usuario_email: str, data: date | str | None = None,
             vencimento: date | str | None = None) -> None:
    """Conclui; com prestador e valor > 0 gera a conta a pagar na mesma transação (RN-11)."""
    usuario = exigir_usuario(usuario_email)
    with erros_do_banco(), transacao() as conn:
        _concluir(conn, id_, usuario, data, vencimento)


def _concluir(conn: psycopg.Connection, id_: int, usuario: str, data: date | str | None,
              vencimento: date | str | None) -> None:
    servico = _travar_servico(conn, id_, ("em_andamento",), "concluir")
    veiculo = _exigir_em_preparacao(conn, servico["veiculo_id"])
    dia = data_operacao(data, minima=servico["data_operacao"])
    prestador = _exigir_prestador(conn, servico["fornecedor_id"])
    if prestador and servico["valor"] > 0:
        vence = data_opcional(vencimento, "Vencimento") or servico["vencimento"] or dia
        financeiro._gerar_contas_pagar(
            conn, fornecedor_id=prestador["id"], favorecido=prestador["nome"],
            descricao=f"{CATEGORIAS[servico['categoria']]}: {servico['descricao']} ({veiculo['placa']})",
            origem="servico_preparacao", documento_id=id_, valor=servico["valor"], parcelas=1,
            primeiro_vencimento=vence, data=dia, usuario=usuario)
    repo.mudar_status_servico(conn, id_, "em_andamento", "concluido", None, dia, usuario)


def cancelar_servico(id_: int, motivo: str, usuario_email: str, data: date | str | None = None) -> None:
    usuario = exigir_usuario(usuario_email)
    motivo = v.texto_obrigatorio(motivo, "Motivo do cancelamento")
    with erros_do_banco(), transacao() as conn:
        servico = _travar_servico(conn, id_, ABERTOS, "cancelar")
        dia = data_operacao(data, minima=servico["data_operacao"])
        repo.mudar_status_servico(conn, id_, servico["status"], "cancelado", motivo, dia, usuario)


# ---------------------------------------------------------------- peças (RN-12)


def usar_peca(veiculo_id: int, acessorio_id: int, quantidade: int | str, usuario_email: str,
              data: date | str | None = None) -> int:
    usuario = exigir_usuario(usuario_email)
    quantidade = inteiro(quantidade, "Quantidade")
    if not acessorio_id:
        raise RegraNegocioError("Escolha a peça ou acessório.")
    with erros_do_banco(), transacao() as conn:
        veiculo = _exigir_em_preparacao(conn, veiculo_id)
        acessorio = cadastros.obter(conn, "acessorios", int(acessorio_id))
        if acessorio is None or not acessorio["ativo"]:
            raise RegraNegocioError("Escolha um acessório ativo.")
        dia = data_operacao(data, minima=_data_minima(conn, veiculo_id))
        peca_id = repo.inserir_peca(conn, {"veiculo_id": veiculo_id, "acessorio_id": acessorio["id"],
                                           "quantidade": quantidade, "data_operacao": dia}, usuario)
        # saldo insuficiente: o trigger do livro-razão recusa e a transação inteira volta
        estoque._saida_acessorio(conn, acessorio["id"], quantidade, origem="preparacao", documento_id=peca_id,
                                 descricao=f"Preparação do veículo {veiculo['placa']}", data=dia, usuario=usuario)
        return peca_id


def devolver_peca(peca_id: int, motivo: str, usuario_email: str, data: date | str | None = None) -> None:
    """Estorna a saída: a peça volta ao estoque e sai do custo do veículo."""
    usuario = exigir_usuario(usuario_email)
    motivo = v.texto_obrigatorio(motivo, "Motivo da devolução")
    with erros_do_banco(), transacao() as conn:
        peca = repo.obter_peca(conn, peca_id)
        if peca is None:
            raise RegraNegocioError("Peça aplicada não encontrada.")
        _exigir_em_preparacao(conn, peca["veiculo_id"])
        dia = data_operacao(data, minima=peca["data_operacao"])
        if not estoque._estornar_documento(conn, "preparacao", peca_id, f"Devolução: {motivo}", dia, usuario):
            raise RegraNegocioError("Esta peça já foi devolvida ao estoque.")


# ---------------------------------------------------------------- liberação (RN-13)


def liberar_para_venda(veiculo_id: int, usuario_email: str, data: date | str | None = None) -> None:
    usuario = exigir_usuario(usuario_email)
    with erros_do_banco(), transacao() as conn:
        _exigir_em_preparacao(conn, veiculo_id)
        abertos = repo.contar_abertos(conn, veiculo_id)
        if abertos:
            raise RegraNegocioError(
                f"Há {abertos} serviço(s) a fazer ou em andamento: conclua ou cancele antes de liberar.")
        dia = data_operacao(data, minima=_data_minima(conn, veiculo_id))
        repo_veiculos.mudar_status(conn, veiculo_id, "em_preparacao", "disponivel", "Liberado para venda",
                                   usuario, dia)


def voltar_para_preparacao(veiculo_id: int, motivo: str, usuario_email: str, data: date | str | None = None) -> None:
    usuario = exigir_usuario(usuario_email)
    motivo = v.texto_obrigatorio(motivo, "Motivo")
    with erros_do_banco(), transacao() as conn:
        veiculo = repo_veiculos.travar(conn, veiculo_id)
        if veiculo is None or veiculo["status"] != "disponivel":
            raise RegraNegocioError("Só veículo 'Disponível' pode voltar para a preparação.")
        dia = data_operacao(data, minima=_data_minima(conn, veiculo_id))
        repo_veiculos.mudar_status(conn, veiculo_id, "disponivel", "em_preparacao", motivo, usuario, dia)
