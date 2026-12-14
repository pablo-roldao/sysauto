"""Painel da tela inicial: o que está pendente em cada módulo, conforme o perfil (RN-30),
e os primeiros passos quando o sistema ainda está vazio. Só leitura."""

from __future__ import annotations

from core.db import transacao
from repositories import painel as repo
from services.permissoes import paginas_visiveis


def pendencias(perfil: str | None) -> list[dict]:
    """Itens com quantidade > 0, cada um com a página (chave de services/permissoes.py)
    onde se resolve e um `extra` opcional: valor vencido (Decimal) ou orçamentos que vencem
    em até 3 dias (int). O perfil só vê as pendências das páginas que ele acessa."""
    with transacao() as conn:
        n = repo.pendencias(conn)
    itens = [
        ("compras", n["compras_rascunho"], "compra(s) antiga(s) em rascunho esperando aprovação", None),
        ("preparacao", n["prontos_liberar"], "veículo(s) sem serviço aberto, pronto(s) para liberar para venda", None),
        ("preparacao", n["servicos_abertos"], "serviço(s) de preparação a fazer ou em andamento", None),
        ("vendas", n["orcamentos_abertos"], "orçamento(s) aberto(s) para fechar a venda",
         n["orcamentos_vencendo"]),
        ("vendas", n["disponiveis"], "veículo(s) disponível(is) para venda", None),
        ("contas_pagar", n["pagar_vencidas"], "conta(s) a pagar vencida(s)", n["pagar_vencidas_valor"]),
        ("contas_pagar", n["pagar_semana"], "conta(s) a pagar nos próximos 7 dias", None),
        ("contas_receber", n["receber_vencidas"], "conta(s) a receber vencida(s)", n["receber_vencidas_valor"]),
        ("contas_receber", n["receber_semana"], "conta(s) a receber nos próximos 7 dias", None),
        ("acessorios", n["acessorios_abaixo_minimo"], "acessório(s) abaixo do estoque mínimo", None),
    ]
    visiveis = paginas_visiveis(perfil)
    return [{"pagina": pagina, "quantidade": qtd, "texto": texto, "extra": extra}
            for pagina, qtd, texto, extra in itens if qtd and pagina in visiveis]


def primeiros_passos() -> list[dict]:
    """Roteiro do ciclo completo, com o que já foi feito marcado."""
    with transacao() as conn:
        f = repo.primeiros_passos(conn)
    return [
        {"pagina": "contas_financeiras", "feito": f["tem_conta"],
         "texto": "Cadastre uma conta financeira (caixa ou banco) e lance o saldo inicial."},
        {"pagina": "compras", "feito": f["tem_compra"],
         "texto": "Registre a compra de um veículo. O vendedor particular pode ser cadastrado no próprio formulário."},
        {"pagina": "preparacao", "feito": f["tem_liberado"],
         "texto": "Na preparação, lance os serviços do carro e libere-o para venda."},
        {"pagina": "vendas", "feito": f["tem_venda"],
         "texto": "Feche a venda. O cliente pode ser cadastrado no próprio formulário."},
        {"pagina": "contas_receber", "feito": False,
         "texto": "Acompanhe as contas a receber e a pagar e o fluxo de caixa."},
    ]
