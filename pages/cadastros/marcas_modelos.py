import streamlit as st

from core.auth import usuario_atual
from pages._ui import Crud
from services import marcas_modelos as svc

usuario = usuario_atual().email

col_marcas, col_modelos = st.columns(2, gap="large")

with col_marcas:
    Crud(
        chave="marcas",
        titulo="Marcas",
        nome_singular="marca",
        colunas={"nome": "Marca", "qtd_modelos": "Modelos ativos"},
        carregar=lambda busca, inativos: svc.listar_marcas(busca, inativos),
        formulario=lambda r: {"nome": st.text_input("Nome da marca *", (r or {}).get("nome") or "", key="marca_nome")},
        criar=lambda d: svc.criar_marca(d["nome"], usuario),
        editar=lambda id_, d: svc.editar_marca(id_, d["nome"], usuario),
        excluir=lambda id_: svc.excluir("marcas", id_, usuario),
        reativar=lambda id_: svc.reativar("marcas", id_, usuario),
    ).render()

with col_modelos:
    marcas_ativas = {m["id"]: m["nome"] for m in svc.listar_marcas()}

    def filtro_marca() -> None:
        st.selectbox("Marca", [None, *marcas_ativas], format_func=lambda i: "Todas" if i is None else marcas_ativas[i],
                     key="modelos_filtro_marca")

    def formulario_modelo(r: dict | None) -> dict:
        r = r or {}
        if r:
            st.text_input("Marca", r.get("marca"), disabled=True, key="modelo_marca_fixa")
            marca_id = r["marca_id"]
        else:
            opcoes = list(marcas_ativas)
            padrao = st.session_state.get("modelos_filtro_marca")
            marca_id = st.selectbox("Marca *", opcoes, format_func=marcas_ativas.get,
                                    index=opcoes.index(padrao) if padrao in opcoes else None,
                                    placeholder="Selecione", key="modelo_marca")
        nome = st.text_input("Nome do modelo *", r.get("nome") or "", key="modelo_nome")
        return {"marca_id": marca_id, "nome": nome}

    def criar_modelo(d: dict) -> int:
        if not d["marca_id"]:
            from services.erros import RegraNegocioError
            raise RegraNegocioError("Selecione a marca.")
        return svc.criar_modelo(d["marca_id"], d["nome"], usuario)

    Crud(
        chave="modelos",
        titulo="Modelos",
        nome_singular="modelo",
        colunas={"marca": "Marca", "nome": "Modelo"},
        filtros_extras=filtro_marca,
        carregar=lambda busca, inativos: svc.listar_modelos(st.session_state.get("modelos_filtro_marca"), busca, inativos),
        formulario=formulario_modelo,
        criar=criar_modelo,
        editar=lambda id_, d: svc.editar_modelo(id_, d["nome"], usuario),
        excluir=lambda id_: svc.excluir("modelos", id_, usuario),
        reativar=lambda id_: svc.reativar("modelos", id_, usuario),
    ).render()
