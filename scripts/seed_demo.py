"""Carrega dados de demonstração para testar o sistema sem começar do zero.

    python -m scripts.seed_demo              # confere o banco e mostra o que será criado
    python -m scripts.seed_demo --confirmar  # grava

Grava no banco configurado (DATABASE_URL no ambiente ou [database] url do secrets.toml).
Tudo passa pelos services, com as mesmas regras, transações e livros-razão do uso real.
Por isso nada pode ser apagado depois: as transações só podem ser estornadas.

Os registros ficam identificáveis para o BI da 2ª VA excluí-los:
- todos têm usuario_email = demonstracao@sysauto.invalid (domínio reservado, nunca é uma
  conta Google);
- compras e vendas têm a observação "Dados de demonstração".

As datas são relativas a hoje (dos últimos 45 dias até ontem). Os orçamentos têm validade que
chega até depois de hoje, porque um orçamento retroativo já vencido libera a reserva na hora (RN-19). O resultado deixa cada tela
num estado pronto para agir: compras em rascunho para aprovar, veículo pronto para liberar,
serviços para iniciar e concluir, orçamento aberto para aprovar e títulos para baixar.

A saída nunca mostra a URL do banco. Em erro inesperado, imprime só o tipo do erro.
"""

from __future__ import annotations

import argparse
import sys
from datetime import date, timedelta

from core.config import database_url
from services import acessorios, compras, despesas, financeiro, marcas_modelos, pessoas, preparacao, veiculos, vendas
from services.erros import RegraNegocioError
from services.validacoes import cnpj_valido, cpf_valido, so_digitos

USUARIO = "demonstracao@sysauto.invalid"
OBS = "Dados de demonstração"
HOJE = date.today()


def d(dias: int) -> date:
    """Data relativa a hoje: d(10) é dez dias atrás; d(-10), daqui a dez dias."""
    return HOJE - timedelta(days=dias)


# ---------------------------------------------------------------- documentos fictícios


def _dv(numeros: str, pesos: list[int]) -> str:
    resto = sum(int(n) * p for n, p in zip(numeros, pesos)) % 11
    return "0" if resto < 2 else str(11 - resto)


def cpf(base: str) -> str:
    """CPF com dígitos verificadores calculados a partir de 9 dígitos."""
    n = base + _dv(base, list(range(10, 1, -1)))
    n += _dv(n, list(range(11, 1, -1)))
    assert cpf_valido(n), n
    return f"{n[:3]}.{n[3:6]}.{n[6:9]}-{n[9:]}"


def cnpj(base: str) -> str:
    """CNPJ com dígitos verificadores calculados a partir de 12 dígitos."""
    pesos = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    n = base + _dv(base, pesos)
    n += _dv(n, [6] + pesos)
    assert cnpj_valido(n), n
    return f"{n[:2]}.{n[2:5]}.{n[5:8]}/{n[8:12]}-{n[12:]}"


# ---------------------------------------------------------------- cadastros

MARCAS = {
    "Fiat": ["Argo", "Mobi", "Toro"],
    "Volkswagen": ["Gol", "Polo", "T-Cross"],
    "Chevrolet": ["Onix", "Tracker"],
    "Hyundai": ["HB20", "Creta"],
    "Toyota": ["Corolla", "Yaris"],
}

VENDEDORES_PARTICULARES = [
    ("Antônio Ferreira Lima", "418326705"), ("Beatriz Costa Ramos", "527419836"),
    ("Cícero Alves Batista", "639152048"), ("Dalva Pereira Nunes", "741863259"),
    ("Edson Rocha Tavares", "852974361"), ("Fabiana Melo Cardoso", "963185472"),
    ("Gilberto Souza Prado", "174296583"), ("Helena Duarte Viana", "285317694"),
]
FORNECEDORES_PJ = {
    "oficina": ("Oficina Mecânica Bom Motor", "345678120001", "oficina"),
    "estetica": ("Brilho Estética Automotiva", "456789230001", "estetica"),
    "despachante": ("Despachante Rápido Documentos", "567891340001", "despachante"),
    "financeira": ("Financeira Crédito Fácil", "678912450001", "financeira"),
    "acessorios": ("Distribuidora Peças & Acessórios", "789123560001", "acessorios"),
}
CLIENTES = [
    ("Maria Aparecida Souza", "PF", "196427358"), ("João Pedro Albuquerque", "PF", "283519647"),
    ("Luciana Barros Teixeira", "PF", "372608159"), ("Rafael Monteiro Dias", "PF", "461795283"),
    ("Sandra Vieira Campos", "PF", "559813462"), ("Transportes Serra Verde Ltda", "PJ", "891234670001"),
]
VENDEDORES_LOJA = [("Carla Mendes", "613942857"), ("Diego Santana", "724153968")]
ACESSORIOS = [
    ("TAP-01", "Tapete de borracha", "120", 4), ("PEL-01", "Película automotiva", "350", 2),
    ("MUL-01", "Central multimídia", "1200", 1), ("ENG-01", "Engate de reboque", "690", 1),
]
CONTAS = {"caixa": ("Caixa da loja", "caixa"), "banco": ("Conta bancária", "banco")}

# placa, chassi, marca, modelo, fabricação, modelo, cor, km, preço anunciado
VEICULOS = {
    "argo": ("SYA1A21", "9BDSYS001AA100001", "Fiat", "Argo", 2020, 2021, "Prata", 42000, "68900"),
    "onix": ("SYA2B32", "9BGSYS002BB200002", "Chevrolet", "Onix", 2019, 2020, "Branco", 55000, "76500"),
    "gol14": ("SYA3C43", "9BWSYS003CC300003", "Volkswagen", "Gol", 2014, 2014, "Preto", 98000, "32900"),
    "hb20": ("SYA4D54", "9BHSYS004DD400004", "Hyundai", "HB20", 2021, 2022, "Azul", 28000, "74900"),
    "polo": ("SYA5E65", "9BWSYS005EE500005", "Volkswagen", "Polo", 2020, 2021, "Cinza", 36000, "82900"),
    "corolla": ("SYA6F76", "9BRSYS006FF600006", "Toyota", "Corolla", 2019, 2019, "Prata", 61000, "95000"),
    "tcross": ("SYA7G87", "9BWSYS007GG700007", "Volkswagen", "T-Cross", 2020, 2020, "Vermelho", 47000, "99900"),
    "mobi": ("SYA8H98", "9BDSYS008HH800008", "Fiat", "Mobi", 2018, 2018, "Branco", 64000, "45900"),
    "gol16": ("SYA9J19", "9BWSYS009JJ900009", "Volkswagen", "Gol", 2016, 2016, "Prata", 87000, "38900"),
    "yaris": ("SYB1K21", "9BRSYS010KK100010", "Toyota", "Yaris", 2020, 2020, "Preto", 39000, "79900"),
    "tracker": ("SYB2L32", "9BGSYS011LL200011", "Chevrolet", "Tracker", 2021, 2021, "Branco", 33000, "118900"),
    "creta": ("SYB3M43", "9BHSYS012MM300012", "Hyundai", "Creta", 2020, 2021, "Cinza", 41000, "112900"),
}


def ficha(ids: dict, chave: str) -> dict:
    placa, chassi, marca, modelo, fab, mod, cor, km, preco = VEICULOS[chave]
    return {"modelo_id": ids["modelos"][(marca, modelo)], "placa": placa, "chassi": chassi,
            "ano_fabricacao": fab, "ano_modelo": mod, "cor": cor, "km": km, "preco_venda": preco,
            "observacoes": OBS}


# ---------------------------------------------------------------- conferência antes de gravar


def conferir() -> list[str]:
    """Só lê o banco. Devolve os conflitos que impediriam a carga (lista vazia = pode gravar)."""
    fornecedores = {so_digitos(f["documento"]) for f in pessoas.listar("fornecedores", incluir_inativos=True)}
    if so_digitos(cnpj(FORNECEDORES_PJ["financeira"][1])) in fornecedores:
        return ["Os dados de demonstração já foram carregados neste banco."]
    conflitos = []
    docs_seed = ({so_digitos(cpf(b)) for _, b in VENDEDORES_PARTICULARES}
                 | {so_digitos(cnpj(b)) for _, b, _ in FORNECEDORES_PJ.values()})
    conflitos += [f"fornecedor com documento {doc}" for doc in sorted(docs_seed & fornecedores)]
    clientes = {so_digitos(c["documento"]) for c in pessoas.listar("clientes", incluir_inativos=True)}
    docs_clientes = {so_digitos(cpf(b) if t == "PF" else cnpj(b)) for _, t, b in CLIENTES}
    conflitos += [f"cliente com documento {doc}" for doc in sorted(docs_clientes & clientes)]
    vendedores_loja = {so_digitos(v["cpf"]) for v in pessoas.listar("vendedores", incluir_inativos=True)}
    conflitos += [f"vendedor com CPF {doc}" for doc in
                  sorted({so_digitos(cpf(b)) for _, b in VENDEDORES_LOJA} & vendedores_loja)]
    codigos = {a["codigo"].upper() for a in acessorios.listar(incluir_inativos=True)}
    conflitos += [f"acessório {c}" for c, *_ in ACESSORIOS if c in codigos]
    contas = {c["nome"].lower() for c in financeiro.listar_contas(incluir_inativos=True)}
    conflitos += [f"conta financeira {n}" for n, _ in CONTAS.values() if n.lower() in contas]
    existentes = veiculos.listar(incluir_inativos=True)
    placas = {v["placa"] for v in existentes}
    chassis = {v["chassi"] for v in existentes}
    for placa, chassi, *_ in VEICULOS.values():
        if placa in placas:
            conflitos.append(f"veículo com placa {placa}")
        if chassi in chassis:
            conflitos.append(f"veículo com chassi {chassi}")
    return conflitos


# ---------------------------------------------------------------- carga


def _cadastros() -> dict:
    ids: dict = {"modelos": {}, "fornecedores": {}, "clientes": [], "vendedores": [], "acessorios": {}, "contas": {}}
    marcas = {m["nome"].lower(): m["id"] for m in marcas_modelos.listar_marcas(incluir_inativos=True)}
    for marca, modelos in MARCAS.items():
        marca_id = marcas.get(marca.lower()) or marcas_modelos.criar_marca(marca, USUARIO)
        existentes = {m["nome"].lower(): m["id"] for m in marcas_modelos.listar_modelos(marca_id, incluir_inativos=True)}
        for modelo in modelos:
            ids["modelos"][(marca, modelo)] = (existentes.get(modelo.lower())
                                               or marcas_modelos.criar_modelo(marca_id, modelo, USUARIO))
    ids["particulares"] = [
        pessoas.criar("fornecedores", {"tipo": "vendedor_particular", "tipo_pessoa": "PF", "nome": nome,
                                       "documento": cpf(base), "cidade": "Garanhuns", "uf": "PE"}, USUARIO)
        for nome, base in VENDEDORES_PARTICULARES]
    for chave, (nome, base, tipo) in FORNECEDORES_PJ.items():
        ids["fornecedores"][chave] = pessoas.criar("fornecedores", {
            "tipo": tipo, "tipo_pessoa": "PJ", "nome": nome, "documento": cnpj(base),
            "cidade": "Garanhuns", "uf": "PE"}, USUARIO)
    for nome, tipo, base in CLIENTES:
        ids["clientes"].append(pessoas.criar("clientes", {
            "tipo_pessoa": tipo, "nome": nome, "documento": cpf(base) if tipo == "PF" else cnpj(base),
            "cidade": "Garanhuns", "uf": "PE"}, USUARIO))
    ids["vendedores"] = [pessoas.criar("vendedores", {"nome": nome, "cpf": cpf(base)}, USUARIO)
                         for nome, base in VENDEDORES_LOJA]
    for codigo, nome, preco, minimo in ACESSORIOS:
        ids["acessorios"][codigo] = acessorios.criar({"codigo": codigo, "nome": nome, "preco_venda": preco,
                                                     "estoque_minimo": minimo}, USUARIO)
    for chave, (nome, tipo) in CONTAS.items():
        ids["contas"][chave] = financeiro.criar_conta({"nome": nome, "tipo": tipo}, USUARIO)
    return ids


def _compra(ids: dict, chave: str, vendedor: int, valor: str, dia: date, pagamentos: list[dict],
            debitos: list[dict] | None = None, aprovar: bool = True) -> tuple[int, int]:
    """Compra de veículo de particular. Devolve (compra_id, veiculo_id)."""
    compra_id = compras.salvar_rascunho(None, {
        "tipo": "veiculo", "fornecedor_id": ids["particulares"][vendedor], "valor_veiculo": valor,
        "data_operacao": dia, "veiculo_novo": ficha(ids, chave), "pagamentos": pagamentos,
        "debitos": debitos or [], "observacoes": OBS}, USUARIO)
    if aprovar:
        compras.aprovar(compra_id, USUARIO)
    return compra_id, compras.detalhe(compra_id)["compra"]["veiculo_id"]


def _servico(veiculo_id: int, categoria: str, descricao: str, valor: str, fornecedor: int | None,
             criado: date, iniciado: date | None = None, concluido: date | None = None,
             vencimento: date | None = None) -> int:
    servico_id = preparacao.salvar_servico(None, {
        "veiculo_id": veiculo_id, "categoria": categoria, "descricao": descricao, "valor": valor,
        "fornecedor_id": fornecedor, "data_operacao": criado}, USUARIO)
    if iniciado:
        preparacao.iniciar(servico_id, USUARIO, iniciado)
    if concluido:
        preparacao.concluir(servico_id, USUARIO, concluido, vencimento)
    return servico_id


def _pagar_primeira(titulos: list[dict], conta: int, dia: date) -> None:
    primeiro = min(titulos, key=lambda t: (t["vencimento"], t["id"]))
    financeiro.baixar_conta_pagar(primeiro["id"], primeiro["valor"], conta, USUARIO, dia)


def carregar() -> dict:
    """Cria o cenário inteiro. Devolve os ids principais (usados pelo teste)."""
    ids = _cadastros()
    caixa, banco = ids["contas"]["caixa"], ids["contas"]["banco"]
    forn, cli, vend, ace = ids["fornecedores"], ids["clientes"], ids["vendedores"], ids["acessorios"]
    pix = lambda valor, conta=banco: {"forma": "pix", "valor": valor, "conta_financeira_id": conta}  # noqa: E731

    # saldo inicial
    financeiro.registrar_aporte(banco, "600000", "Saldo inicial (demonstração)", USUARIO, d(45))
    financeiro.registrar_aporte(caixa, "10000", "Saldo inicial (demonstração)", USUARIO, d(45))

    # acessórios: compra parcelada em 2x, 1ª parcela paga
    compra_ace = compras.salvar_rascunho(None, {
        "tipo": "acessorios", "fornecedor_id": forn["acessorios"], "data_operacao": d(40), "observacoes": OBS,
        "itens": [{"acessorio_id": ace["TAP-01"], "quantidade": 10, "custo_unitario": "45"},
                  {"acessorio_id": ace["PEL-01"], "quantidade": 6, "custo_unitario": "180"},
                  {"acessorio_id": ace["MUL-01"], "quantidade": 4, "custo_unitario": "650"},
                  {"acessorio_id": ace["ENG-01"], "quantidade": 3, "custo_unitario": "320"}],
        "pagamentos": [{"forma": "parcelado", "valor": "5090", "parcelas": 2, "primeiro_vencimento": d(10)}]},
        USUARIO)
    compras.aprovar(compra_ace, USUARIO)
    _pagar_primeira(compras.detalhe(compra_ace)["contas_pagar"], banco, d(10))

    # Argo: comprado, preparado e vendido com financiamento; financiamento recebido, retorno em aberto
    _, argo = _compra(ids, "argo", 0, "58000", d(42), [pix("58000")])
    mecanica = _servico(argo, "mecanica", "Revisão completa e troca de pastilhas", "1500", forn["oficina"],
                        d(42), d(41), d(38), d(30))
    _servico(argo, "estetica", "Polimento e higienização", "600", forn["estetica"], d(41), d(40), d(37), d(-15))
    preparacao.liberar_para_venda(argo, USUARIO, d(36))
    [conta_oficina] = [t for t in preparacao.detalhe(argo)["contas_pagar"] if t["documento_id"] == mecanica]
    financeiro.baixar_conta_pagar(conta_oficina["id"], conta_oficina["valor"], banco, USUARIO, d(30))
    venda_argo = vendas.salvar_orcamento(None, {
        "cliente_id": cli[0], "vendedor_id": vend[0], "data_operacao": d(30), "validade_dias": 60,
        "observacoes": OBS,
        "itens": [{"veiculo_id": argo, "preco_unitario": "68900"},
                  {"acessorio_id": ace["PEL-01"], "quantidade": 1, "preco_unitario": "350"}],
        "pagamentos": [{"forma": "financiamento", "valor": "45000", "fornecedor_id": forn["financeira"],
                        "percentual_retorno": "2", "primeiro_vencimento": d(10)},
                       pix("24250")]}, USUARIO)
    vendas.aprovar(venda_argo, USUARIO, d(28))
    [financiamento] = [t for t in vendas.detalhe(venda_argo)["contas_receber"] if t["origem"] == "venda_financiamento"]
    financeiro.baixar_conta_receber(financiamento["id"], financiamento["valor"], banco, USUARIO, d(9))

    # Onix: compra parcelada 3x (1ª paga); venda com troca (Gol 2014), parcelado próprio e dinheiro
    compra_onix, onix = _compra(ids, "onix", 1, "64000", d(40),
                                [{"forma": "parcelado", "valor": "64000", "parcelas": 3, "primeiro_vencimento": d(10)}])
    _pagar_primeira(compras.detalhe(compra_onix)["contas_pagar"], banco, d(10))
    _servico(onix, "mecanica", "Troca de óleo, filtros e correia dentada", "900", forn["oficina"],
             d(39), d(38), d(36), d(-5))
    preparacao.liberar_para_venda(onix, USUARIO, d(35))
    venda_onix = vendas.salvar_orcamento(None, {
        "cliente_id": cli[1], "vendedor_id": vend[1], "data_operacao": d(22), "validade_dias": 60,
        "observacoes": OBS,
        "itens": [{"veiculo_id": onix, "preco_unitario": "76500"},
                  {"acessorio_id": ace["MUL-01"], "quantidade": 1, "preco_unitario": "1200"}],
        "pagamentos": [{"forma": "troca", "valor": "22000", "veiculo_novo": ficha(ids, "gol14")},
                       {"forma": "parcelado", "valor": "30000", "parcelas": 6, "primeiro_vencimento": d(-10)},
                       {"forma": "dinheiro", "valor": "25700", "conta_financeira_id": caixa}]}, USUARIO)
    vendas.aprovar(venda_onix, USUARIO, d(20))
    [gol14] = [p["veiculo_id"] for p in vendas.detalhe(venda_onix)["pagamentos"] if p["forma"] == "troca"]
    _servico(gol14, "documentacao", "Transferência e vistoria", "350", forn["despachante"], d(19))

    # HB20: preparado e disponível; orçamento recusado (a reserva é liberada)
    _, hb20 = _compra(ids, "hb20", 2, "62000", d(35), [pix("62000")])
    _servico(hb20, "estetica", "Polimento técnico", "800", forn["estetica"], d(34), d(34), d(33), d(-20))
    preparacao.liberar_para_venda(hb20, USUARIO, d(32))
    orc_hb20 = vendas.salvar_orcamento(None, {
        "cliente_id": cli[2], "vendedor_id": vend[0], "data_operacao": d(15), "validade_dias": 30,
        "observacoes": OBS, "itens": [{"veiculo_id": hb20, "preco_unitario": "74900"}],
        "pagamentos": [pix("74900")]}, USUARIO)
    vendas.recusar(orc_hb20, "Cliente desistiu da compra", USUARIO, d(12))

    # Polo: disponível, pronto para um orçamento
    _, polo = _compra(ids, "polo", 3, "70000", d(33),
                      [{"forma": "transferencia", "valor": "70000", "conta_financeira_id": banco}])
    preparacao.liberar_para_venda(polo, USUARIO, d(31))

    # Corolla: orçamento aberto (validade de 60 dias) com sinal, pronto para aprovar
    _, corolla = _compra(ids, "corolla", 4, "78000", d(30),
                         [{"forma": "transferencia", "valor": "78000", "conta_financeira_id": banco}])
    preparacao.liberar_para_venda(corolla, USUARIO, d(29))
    orc_corolla = vendas.salvar_orcamento(None, {
        "cliente_id": cli[5], "vendedor_id": vend[1], "data_operacao": d(1), "validade_dias": 60,
        "observacoes": OBS, "itens": [{"veiculo_id": corolla, "preco_unitario": "95000"}],
        "pagamentos": [{"forma": "financiamento", "valor": "60000", "fornecedor_id": forn["financeira"],
                        "percentual_retorno": "1.5", "primeiro_vencimento": d(-30)},
                       pix("30000")]}, USUARIO)
    vendas.registrar_sinal(orc_corolla, {"forma": "dinheiro", "valor": "5000", "conta_financeira_id": caixa,
                                         "data_operacao": d(1)}, USUARIO)

    # T-Cross: IPVA descontado do vendedor; mecânica em andamento e funilaria a fazer
    _, tcross = _compra(ids, "tcross", 5, "85000", d(25), [pix("82900")], debitos=[
        {"tipo": "ipva", "credor": "DETRAN-PE", "valor": "2100", "descontado": True, "vencimento": d(-15)},
        {"tipo": "multa", "credor": "DETRAN-PE", "valor": "195", "descontado": False}])
    _servico(tcross, "mecanica", "Suspensão dianteira", "1800", forn["oficina"], d(24), d(20))
    _servico(tcross, "funilaria", "Reparo no para-choque traseiro", "1200", forn["oficina"], d(24))

    # Mobi: estética concluída (equipe própria) e tapete aplicado; pronto para liberar
    _, mobi = _compra(ids, "mobi", 6, "38000", d(20), [pix("38000")])
    _servico(mobi, "estetica", "Lavagem técnica (equipe própria)", "450", None, d(19), d(18), d(17))
    preparacao.usar_peca(mobi, ace["TAP-01"], 1, USUARIO, d(17))

    # Gol 2016: compra aprovada e cancelada (estorno), a ficha volta a cadastrada
    compra_gol16, _ = _compra(ids, "gol16", 7, "30000", d(38), [pix("30000")])
    compras.cancelar(compra_gol16, "Vendedor desistiu da venda", USUARIO, d(37))

    # Yaris: ficha cadastrada, disponível para entrar como troca
    veiculos.criar(ficha(ids, "yaris"), USUARIO)

    # compras em rascunho, esperando aprovação
    compra_tracker, _ = _compra(ids, "tracker", 0, "98000", d(2), [pix("98000")], aprovar=False)
    compra_creta, _ = _compra(ids, "creta", 3, "92000", d(1),
                              [{"forma": "parcelado", "valor": "92000", "parcelas": 4, "primeiro_vencimento": d(-30)}],
                              aprovar=False)

    # despesas gerais e uma transferência do caixa para o banco
    despesas.criar({"categoria": "aluguel", "descricao": "Aluguel do pátio", "favorecido": "Imobiliária Centro", "valor": "3500",
                    "data_operacao": d(30), "ja_paga": True, "conta_financeira_id": banco}, USUARIO)
    despesas.criar({"categoria": "utilidades", "descricao": "Energia elétrica", "favorecido": "Companhia de energia", "valor": "780",
                    "data_operacao": d(5), "primeiro_vencimento": d(-10)}, USUARIO)
    financeiro.transferir(caixa, banco, "20000", "Depósito do caixa (demonstração)", USUARIO, d(10))

    return {"caixa": caixa, "banco": banco, "compra_tracker": compra_tracker, "compra_creta": compra_creta,
            "mobi": mobi, "orcamento_corolla": orc_corolla, "corolla": corolla, "tcross": tcross, "gol14": gol14}


RESUMO = """\
Será criado (usuario_email = {usuario}):
- cadastros: 5 marcas e 12 modelos (reaproveita os que já existem), 8 vendedores particulares,
  5 fornecedores, 6 clientes, 2 vendedores, 4 acessórios e as contas "Caixa da loja" e "Conta bancária";
- 12 veículos, um em cada etapa:
  - vendidos: Argo e Onix (títulos a receber em aberto);
  - em preparação: Gol 2014 (da troca), T-Cross (serviços abertos) e Mobi (pronto para liberar);
  - disponíveis: HB20 e Polo; reservado: Corolla, com orçamento aberto e sinal, pronto para aprovar;
  - cadastrados: Gol 2016 (compra cancelada) e Yaris;
  - compras em rascunho, prontas para aprovar: Tracker e Creta;
- despesas (aluguel pago e energia em aberto), baixas e uma transferência."""


def main(argv: list[str] | None = None) -> int:
    args = argparse.ArgumentParser(description="Carrega dados de demonstração pelos services.")
    args.add_argument("--confirmar", action="store_true", help="grava no banco (sem isso, só confere)")
    opcoes = args.parse_args(argv)
    if not database_url():
        print("Banco não configurado: defina DATABASE_URL ou [database] url no secrets.toml.")
        return 1
    etapa = "conferência do banco"
    try:
        conflitos = conferir()
        if conflitos:
            print("Nada foi gravado. Conflitos encontrados:")
            print("\n".join(f"- {c}" for c in conflitos))
            return 1
        print(RESUMO.format(usuario=USUARIO))
        if not opcoes.confirmar:
            print("\nNada foi gravado. Para gravar, rode de novo com --confirmar.")
            return 0
        etapa = "carga"
        carregar()
    except RegraNegocioError as erro:
        print(f"Erro na {etapa}: {erro}")
        return 1
    except Exception as erro:  # a mensagem do driver pode conter host e usuário: mostra só o tipo
        print(f"Erro na {etapa}: {type(erro).__name__}")
        return 1
    print(f"\nDados de demonstração gravados ({HOJE:%d/%m/%Y}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
