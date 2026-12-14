"""Páginas do app: chave da matriz de permissões (services/permissoes.py) -> arquivo,
título e ícone. Usado pelo menu (app.py) e pelos atalhos de próximo passo das telas."""

from __future__ import annotations

ROTAS: dict[str, tuple[str, str, str]] = {
    "inicio": ("pages/inicio.py", "Início", ":material/home:"),
    "clientes": ("pages/cadastros/clientes.py", "Clientes", ":material/person:"),
    "fornecedores": ("pages/cadastros/fornecedores.py", "Fornecedores", ":material/handshake:"),
    "vendedores": ("pages/cadastros/vendedores.py", "Vendedores", ":material/badge:"),
    "marcas_modelos": ("pages/cadastros/marcas_modelos.py", "Marcas e modelos", ":material/sell:"),
    "compras": ("pages/compras/compras.py", "Compras", ":material/shopping_cart:"),
    "veiculos": ("pages/estoque/veiculos.py", "Veículos", ":material/directions_car:"),
    "acessorios": ("pages/estoque/acessorios.py", "Acessórios e peças", ":material/build:"),
    "preparacao": ("pages/preparacao/preparacao.py", "Preparação", ":material/car_repair:"),
    "vendas": ("pages/vendas/vendas.py", "Vendas", ":material/point_of_sale:"),
    "contas_financeiras": ("pages/financeiro/contas_financeiras.py", "Contas financeiras",
                           ":material/account_balance:"),
    "contas_pagar": ("pages/financeiro/contas_pagar.py", "Contas a pagar", ":material/receipt_long:"),
    "contas_receber": ("pages/financeiro/contas_receber.py", "Contas a receber", ":material/request_quote:"),
    "despesas": ("pages/financeiro/despesas.py", "Despesas", ":material/payments:"),
    "fluxo_caixa": ("pages/financeiro/fluxo_caixa.py", "Fluxo de caixa", ":material/monitoring:"),
    "usuarios": ("pages/admin/usuarios.py", "Usuários", ":material/manage_accounts:"),
}

SECOES: dict[str, list[str]] = {
    "": ["inicio"],
    "Cadastros": ["clientes", "fornecedores", "vendedores", "marcas_modelos"],
    "Compras": ["compras"],
    "Estoque": ["veiculos", "acessorios"],
    "Preparação": ["preparacao"],
    "Vendas": ["vendas"],
    "Financeiro": ["contas_financeiras", "contas_pagar", "contas_receber", "despesas", "fluxo_caixa"],
    "Administração": ["usuarios"],
}
