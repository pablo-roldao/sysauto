import streamlit as st

from core.auth import usuario_atual

usuario = usuario_atual()
st.title("SysAuto")
st.subheader(f"Olá, {usuario.nome.split()[0]}")
st.markdown(
    """
ERP da corretora de veículos seminovos. Use o menu lateral:

- **Cadastros**: clientes, fornecedores (vendedores particulares, oficinas, despachantes, financeiras), vendedores, marcas e modelos.
- **Estoque**: fichas de veículos e acessórios/peças.
- **Compras, Preparação, Vendas, Financeiro**: próximas etapas.
"""
)
