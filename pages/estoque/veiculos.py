from datetime import date

import streamlit as st

from core.auth import usuario_atual
from pages._ui import Crud, formatar_moeda, selecionar_opcao
from services import marcas_modelos, veiculos as svc
from services.permissoes import pode_editar

usuario = usuario_atual().email
somente_leitura = not pode_editar(usuario_atual().perfil, "veiculos")
FILTRO_STATUS = {"": "Todos os status", **svc.STATUS}


def filtro_status() -> None:
    selecionar_opcao("Status", FILTRO_STATUS, st.session_state.get("veic_filtro_status"), "veic_filtro_status")


def formulario(r: dict | None) -> dict:
    r = r or {}
    marcas = {m["id"]: m["nome"] for m in marcas_modelos.listar_marcas()}
    if not marcas:
        st.warning("Cadastre marcas e modelos antes (Cadastros > Marcas e modelos).")
    c1, c2 = st.columns(2)
    lista_marcas = list(marcas)
    marca_id = c1.selectbox("Marca *", lista_marcas, format_func=marcas.get, placeholder="Selecione",
                            index=lista_marcas.index(r["marca_id"]) if r.get("marca_id") in lista_marcas else None,
                            key="veic_marca")
    modelos = {m["id"]: m["nome"] for m in marcas_modelos.listar_modelos(marca_id)} if marca_id else {}
    lista_modelos = list(modelos)
    modelo_id = c2.selectbox("Modelo *", lista_modelos, format_func=modelos.get, placeholder="Selecione",
                             index=lista_modelos.index(r["modelo_id"]) if r.get("modelo_id") in lista_modelos else None,
                             key="veic_modelo")
    c3, c4, c5 = st.columns(3)
    placa = c3.text_input("Placa *", r.get("placa") or "", key="veic_placa", placeholder="ABC1D23 ou ABC-1234")
    chassi = c4.text_input("Chassi *", r.get("chassi") or "", key="veic_chassi", max_chars=17)
    renavam = c5.text_input("RENAVAM", r.get("renavam") or "", key="veic_renavam")
    ano_atual = date.today().year
    c6, c7, c8 = st.columns(3)
    fabricacao = c6.number_input("Ano de fabricação *", value=int(r.get("ano_fabricacao") or ano_atual), step=1,
                                 key="veic_ano_fab")
    modelo_ano = c7.number_input("Ano do modelo *", value=int(r.get("ano_modelo") or ano_atual), step=1,
                                 key="veic_ano_mod")
    km = c8.number_input("Quilometragem", value=int(r.get("km") or 0), step=1000, min_value=0, key="veic_km")
    c9, c10, c11 = st.columns(3)
    cor = c9.text_input("Cor", r.get("cor") or "", key="veic_cor")
    with c10:
        combustivel = selecionar_opcao("Combustível", svc.COMBUSTIVEIS, r.get("combustivel"), "veic_comb")
    with c11:
        cambio = selecionar_opcao("Câmbio", svc.CAMBIOS, r.get("cambio"), "veic_cambio")
    preco = st.text_input("Preço de venda anunciado (R$) *",
                          f"{r['preco_venda']:.2f}".replace(".", ",") if r else "", key="veic_preco",
                          placeholder="0,00")
    observacoes = st.text_area("Observações", r.get("observacoes") or "", key="veic_obs")
    if r:
        st.caption(f"Status atual: {svc.STATUS[r['status']]}. O status muda pelas operações de compra, "
                   "preparação e venda, não por edição.")
    return {"modelo_id": modelo_id, "placa": placa, "chassi": chassi, "renavam": renavam,
            "ano_fabricacao": fabricacao, "ano_modelo": modelo_ano, "km": km, "cor": cor,
            "combustivel": combustivel, "cambio": cambio, "preco_venda": preco, "observacoes": observacoes}


Crud(
    chave="veiculos",
    titulo="Veículos",
    nome_singular="veículo",
    colunas={"placa": "Placa", "marca": "Marca", "modelo": "Modelo", "ano_modelo": "Ano",
             "cor": "Cor", "km": "Km", "preco_venda": "Preço anunciado", "status": "Status"},
    formatadores={"preco_venda": formatar_moeda, "status": svc.STATUS.get},
    descrever=lambda r: f"{r['marca']} {r['modelo']} ({r['placa']})",
    filtros_extras=filtro_status,
    carregar=lambda busca, inativos: svc.listar(busca, inativos, st.session_state.get("veic_filtro_status") or None),
    formulario=formulario,
    criar=lambda d: svc.criar(d, usuario),
    editar=lambda id_, d: svc.editar(id_, d, usuario),
    excluir=lambda id_: svc.excluir(id_, usuario),
    reativar=lambda id_: svc.reativar(id_, usuario),
    somente_leitura=somente_leitura,
).render()
