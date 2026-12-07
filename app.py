"""Ponto de entrada do SysAuto: exige login e monta a navegação por módulo."""

import streamlit as st

from core.auth import (
    acesso_negado,
    exigir_login_google,
    guardar_usuario,
    tela_configuracao_pendente,
)
from core.config import pendencias_configuracao
from services import permissoes
from services import usuarios as usuarios_service

st.set_page_config(page_title="SysAuto", page_icon=":material/directions_car:", layout="wide")

pendencias = pendencias_configuracao()
if pendencias:
    tela_configuracao_pendente(pendencias)

email, nome = exigir_login_google()

try:
    usuario = usuarios_service.autorizar(email, nome)
except Exception as erro:  # banco fora do ar ou mal configurado
    st.error(f"Não foi possível conectar ao banco de dados: {type(erro).__name__}. Verifique [database] url.")
    st.stop()

if usuario is None:
    acesso_negado(email)

sessao = guardar_usuario(usuario)


# seção -> [(chave da matriz em services/permissoes.py, página)]
MENU = {
    "": [("inicio", st.Page("pages/inicio.py", title="Início", icon=":material/home:", default=True))],
    "Cadastros": [
        ("clientes", st.Page("pages/cadastros/clientes.py", title="Clientes", icon=":material/person:")),
        ("fornecedores", st.Page("pages/cadastros/fornecedores.py", title="Fornecedores", icon=":material/handshake:")),
        ("vendedores", st.Page("pages/cadastros/vendedores.py", title="Vendedores", icon=":material/badge:")),
        ("marcas_modelos", st.Page("pages/cadastros/marcas_modelos.py", title="Marcas e modelos",
                                   icon=":material/sell:")),
    ],
    "Compras": [("compras", st.Page("pages/compras/compras.py", title="Compras", icon=":material/shopping_cart:"))],
    "Estoque": [
        ("veiculos", st.Page("pages/estoque/veiculos.py", title="Veículos", icon=":material/directions_car:")),
        ("acessorios", st.Page("pages/estoque/acessorios.py", title="Acessórios e peças", icon=":material/build:")),
    ],
    "Preparação": [("preparacao", st.Page("pages/preparacao/preparacao.py", title="Preparação",
                                          icon=":material/car_repair:"))],
    "Vendas": [("vendas", st.Page("pages/vendas/vendas.py", title="Vendas", icon=":material/point_of_sale:"))],
    "Financeiro": [
        ("contas_financeiras", st.Page("pages/financeiro/contas_financeiras.py", title="Contas financeiras",
                                       icon=":material/account_balance:")),
        ("contas_pagar", st.Page("pages/financeiro/contas_pagar.py", title="Contas a pagar",
                                 icon=":material/receipt_long:")),
        ("contas_receber", st.Page("pages/financeiro/contas_receber.py", title="Contas a receber",
                                   icon=":material/request_quote:")),
        ("despesas", st.Page("pages/financeiro/despesas.py", title="Despesas", icon=":material/payments:")),
        ("fluxo_caixa", st.Page("pages/financeiro/fluxo_caixa.py", title="Fluxo de caixa",
                                icon=":material/monitoring:")),
    ],
    "Administração": [("usuarios", st.Page("pages/admin/usuarios.py", title="Usuários",
                                           icon=":material/manage_accounts:"))],
}

# Só as páginas do perfil entram no st.navigation: as demais nem têm rota (RN-30).
visiveis = permissoes.paginas_visiveis(sessao.perfil)
paginas = {}
for secao, itens in MENU.items():
    permitidas = [pagina for chave, pagina in itens if chave in visiveis]
    if permitidas:
        paginas[secao] = permitidas

with st.sidebar:
    st.markdown(f"**{sessao.nome}**  \n{sessao.email}  \nPerfil: {usuarios_service.PERFIS[sessao.perfil]}")
    st.button("Sair", on_click=st.logout, icon=":material/logout:")

st.navigation(paginas).run()
