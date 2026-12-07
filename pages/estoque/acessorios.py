import pandas as pd
import streamlit as st

from core.auth import usuario_atual
from pages._ui import Crud, executar, formatar_data, formatar_moeda
from services import acessorios as svc
from services import estoque
from services.permissoes import pode_editar

usuario = usuario_atual().email
somente_leitura = not pode_editar(usuario_atual().perfil, "acessorios")


def formulario(r: dict | None) -> dict:
    r = r or {}
    c1, c2 = st.columns([1, 3])
    codigo = c1.text_input("Código *", r.get("codigo") or "", key="ac_codigo")
    nome = c2.text_input("Nome *", r.get("nome") or "", key="ac_nome")
    descricao = st.text_area("Descrição", r.get("descricao") or "", key="ac_desc")
    c3, c4 = st.columns(2)
    preco = c3.text_input("Preço de venda (R$) *", f"{r['preco_venda']:.2f}".replace(".", ",") if r else "",
                          key="ac_preco", placeholder="0,00")
    minimo = c4.number_input("Estoque mínimo *", value=int(r.get("estoque_minimo") or 0), step=1, key="ac_minimo")
    st.caption("O saldo e o custo médio são calculados pelas movimentações de estoque (compras, "
               "ajustes de inventário e, depois, preparação e vendas).")
    return {"codigo": codigo, "nome": nome, "descricao": descricao, "preco_venda": preco, "estoque_minimo": minimo}




def filtro_minimo() -> None:
    st.toggle("Só abaixo do estoque mínimo", key="ac_abaixo_minimo")


def saldo_com_alerta(r: dict) -> str:
    return f"⚠ {r['saldo']}" if r["abaixo_minimo"] else str(r["saldo"])


def detalhe(r: dict) -> None:
    with st.container(border=True):
        st.subheader(f"{r['codigo']} - {r['nome']}")
        c1, c2, c3 = st.columns(3)
        c1.metric("Saldo", r["saldo"], border=True)
        c2.metric("Custo médio", formatar_moeda(r["custo_medio"]) or "—", border=True)
        c3.metric("Valor em estoque", formatar_moeda(r["valor_estoque"]), border=True)
        if r["abaixo_minimo"]:
            st.warning(f"Abaixo do estoque mínimo ({r['estoque_minimo']}).", icon=":material/warning:")
        movimentos = estoque.movimentacoes_acessorio(r["id"])
        if movimentos:
            st.dataframe(
                pd.DataFrame([{
                    "Data": formatar_data(m["data_operacao"]),
                    "Tipo": "Entrada" if m["tipo"] == "entrada" else "Saída",
                    "Origem": estoque.ORIGENS[m["origem"]],
                    "Quantidade": m["quantidade"] if m["tipo"] == "entrada" else -m["quantidade"],
                    "Custo unitário": formatar_moeda(m["custo_unitario"]),
                    "Descrição": m["descricao"],
                    "Usuário": m["usuario_email"],
                } for m in movimentos]),
                hide_index=True, alt=f"Movimentações de estoque de {r['nome']}",
            )
        else:
            st.caption("Sem movimentações ainda: o saldo entra pela compra de acessórios.")
        if not somente_leitura:
            with st.expander("Ajuste de inventário", icon=":material/inventory:"):
                c4, c5 = st.columns(2)
                quantidade = c4.number_input("Quantidade (+ sobra, − perda/avaria)", step=1, value=0,
                                             key="ac_ajuste_qtd")
                custo = c5.text_input("Custo unitário (só para sobra; vazio = custo médio)", key="ac_ajuste_custo",
                                      placeholder="0,00")
                motivo = st.text_input("Motivo *", key="ac_ajuste_motivo")
                if st.button("Registrar ajuste", key="ac_ajuste_salvar", icon=":material/save:"):
                    if executar(lambda: estoque.ajustar_acessorio(r["id"], quantidade, motivo, usuario, custo or None),
                                "Ajuste registrado."):
                        st.rerun()


Crud(
    chave="acessorios",
    titulo="Acessórios e peças",
    nome_singular="acessório",
    colunas={"codigo": "Código", "nome": "Nome", "preco_venda": "Preço de venda", "saldo_alerta": "Saldo",
             "estoque_minimo": "Estoque mínimo", "custo_medio": "Custo médio", "valor_estoque": "Valor em estoque"},
    formatadores={"preco_venda": formatar_moeda, "custo_medio": formatar_moeda, "valor_estoque": formatar_moeda},
    carregar=lambda busca, inativos: [{**r, "saldo_alerta": saldo_com_alerta(r)} for r in
                                      svc.listar(busca, inativos, st.session_state.get("ac_abaixo_minimo", False))],
    filtros_extras=filtro_minimo,
    detalhe=detalhe,
    formulario=formulario,
    criar=lambda d: svc.criar(d, usuario),
    editar=lambda id_, d: svc.editar(id_, d, usuario),
    excluir=lambda id_: svc.excluir(id_, usuario),
    reativar=lambda id_: svc.reativar(id_, usuario),
    somente_leitura=somente_leitura,
).render()
