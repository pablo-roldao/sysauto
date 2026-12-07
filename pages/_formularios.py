"""Formulários reaproveitados por mais de uma tela. Só interface."""

from datetime import date

import streamlit as st

from pages._ui import selecionar_opcao
from services import marcas_modelos, veiculos


def formulario_veiculo(r: dict | None, prefixo: str = "veic") -> dict:
    """Campos da ficha do veículo (tela Veículos e "novo veículo" na compra)."""
    r = r or {}
    marcas = {m["id"]: m["nome"] for m in marcas_modelos.listar_marcas()}
    if not marcas:
        st.warning("Cadastre marcas e modelos antes (Cadastros > Marcas e modelos).")
    c1, c2 = st.columns(2)
    lista_marcas = list(marcas)
    marca_id = c1.selectbox("Marca *", lista_marcas, format_func=marcas.get, placeholder="Selecione",
                            index=lista_marcas.index(r["marca_id"]) if r.get("marca_id") in lista_marcas else None,
                            key=f"{prefixo}_marca")
    modelos = {m["id"]: m["nome"] for m in marcas_modelos.listar_modelos(marca_id)} if marca_id else {}
    lista_modelos = list(modelos)
    modelo_id = c2.selectbox("Modelo *", lista_modelos, format_func=modelos.get, placeholder="Selecione",
                             index=lista_modelos.index(r["modelo_id"]) if r.get("modelo_id") in lista_modelos else None,
                             key=f"{prefixo}_modelo")
    c3, c4, c5 = st.columns(3)
    placa = c3.text_input("Placa *", r.get("placa") or "", key=f"{prefixo}_placa", placeholder="ABC1D23 ou ABC-1234")
    chassi = c4.text_input("Chassi *", r.get("chassi") or "", key=f"{prefixo}_chassi", max_chars=17)
    renavam = c5.text_input("RENAVAM", r.get("renavam") or "", key=f"{prefixo}_renavam")
    ano_atual = date.today().year
    c6, c7, c8 = st.columns(3)
    fabricacao = c6.number_input("Ano de fabricação *", value=int(r.get("ano_fabricacao") or ano_atual), step=1,
                                 key=f"{prefixo}_ano_fab")
    modelo_ano = c7.number_input("Ano do modelo *", value=int(r.get("ano_modelo") or ano_atual), step=1,
                                 key=f"{prefixo}_ano_mod")
    km = c8.number_input("Quilometragem", value=int(r.get("km") or 0), step=1000, min_value=0, key=f"{prefixo}_km")
    c9, c10, c11 = st.columns(3)
    cor = c9.text_input("Cor", r.get("cor") or "", key=f"{prefixo}_cor")
    with c10:
        combustivel = selecionar_opcao("Combustível", veiculos.COMBUSTIVEIS, r.get("combustivel"), f"{prefixo}_comb")
    with c11:
        cambio = selecionar_opcao("Câmbio", veiculos.CAMBIOS, r.get("cambio"), f"{prefixo}_cambio")
    preco = st.text_input("Preço de venda anunciado (R$) *",
                          f"{r['preco_venda']:.2f}".replace(".", ",") if r else "", key=f"{prefixo}_preco",
                          placeholder="0,00")
    observacoes = st.text_area("Observações", r.get("observacoes") or "", key=f"{prefixo}_obs")
    if r:
        st.caption(f"Status atual: {veiculos.STATUS[r['status']]}. O status muda pelas operações de compra, "
                   "preparação e venda, não por edição.")
    return {"modelo_id": modelo_id, "placa": placa, "chassi": chassi, "renavam": renavam,
            "ano_fabricacao": fabricacao, "ano_modelo": modelo_ano, "km": km, "cor": cor,
            "combustivel": combustivel, "cambio": cambio, "preco_venda": preco, "observacoes": observacoes}
