"""Contas financeiras (caixa e bancos). O saldo é a soma das movimentações (RN-25)."""

import streamlit as st

from core.auth import usuario_atual
from pages._ui import Crud, formatar_moeda, selecionar_opcao
from services import financeiro as svc

usuario = usuario_atual().email


def formulario(r: dict | None) -> dict:
    r = r or {}
    c1, c2 = st.columns([3, 1])
    nome = c1.text_input("Nome *", r.get("nome") or "", key="cf_nome", placeholder="Caixa, Banco do Brasil...")
    with c2:
        tipo = selecionar_opcao("Tipo *", svc.TIPOS_CONTA, r.get("tipo"), "cf_tipo")
    c3, c4, c5 = st.columns(3)
    banco = c3.text_input("Banco", r.get("banco") or "", key="cf_banco")
    agencia = c4.text_input("Agência", r.get("agencia") or "", key="cf_agencia")
    conta = c5.text_input("Conta", r.get("conta") or "", key="cf_conta")
    st.caption("O saldo não é digitado: vem das movimentações (pagamentos de compras, baixas, estornos).")
    return {"nome": nome, "tipo": tipo, "banco": banco, "agencia": agencia, "conta": conta}


Crud(
    chave="contas_financeiras",
    titulo="Contas financeiras",
    nome_singular="conta",
    colunas={"nome": "Nome", "tipo": "Tipo", "banco": "Banco", "agencia": "Agência", "conta": "Conta",
             "saldo": "Saldo"},
    formatadores={"tipo": svc.TIPOS_CONTA.get, "saldo": formatar_moeda},
    carregar=lambda busca, inativos: svc.listar_contas(busca, inativos),
    formulario=formulario,
    criar=lambda d: svc.criar_conta(d, usuario),
    editar=lambda id_, d: svc.editar_conta(id_, d, usuario),
    excluir=lambda id_: svc.excluir_conta(id_, usuario),
    reativar=lambda id_: svc.reativar_conta(id_, usuario),
).render()
