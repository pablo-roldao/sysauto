import streamlit as st

from core.auth import usuario_atual
from pages._formularios import formulario_veiculo
from pages._ui import Crud, formatar_moeda, selecionar_opcao
from services import vendas
from services import veiculos as svc
from services.erros import RegraNegocioError
from services.permissoes import pode_editar

usuario = usuario_atual().email
try:  # reservas de orçamentos vencidos voltam a 'disponivel' (não há processo agendado)
    vendas.liberar_reservas_vencidas(usuario)
except RegraNegocioError as erro:
    st.error(str(erro))
somente_leitura = not pode_editar(usuario_atual().perfil, "veiculos")
FILTRO_STATUS = {"": "Todos os status", **svc.STATUS}


def filtro_status() -> None:
    selecionar_opcao("Status", FILTRO_STATUS, st.session_state.get("veic_filtro_status"), "veic_filtro_status")


Crud(
    chave="veiculos",
    titulo="Veículos",
    nome_singular="veículo",
    colunas={"placa": "Placa", "marca": "Marca", "modelo": "Modelo", "ano_modelo": "Ano",
             "cor": "Cor", "km": "Km", "preco_venda": "Preço anunciado", "status": "Status",
             "dias_em_estoque": "Dias em estoque", "custo_acumulado": "Custo acumulado"},
    formatadores={"preco_venda": formatar_moeda, "status": svc.STATUS.get,
                  "custo_acumulado": lambda c: formatar_moeda(c) if c else ""},
    descrever=lambda r: f"{r['marca']} {r['modelo']} ({r['placa']})",
    filtros_extras=filtro_status,
    carregar=lambda busca, inativos: svc.listar(busca, inativos, st.session_state.get("veic_filtro_status") or None),
    formulario=formulario_veiculo,
    criar=lambda d: svc.criar(d, usuario),
    editar=lambda id_, d: svc.editar(id_, d, usuario),
    excluir=lambda id_: svc.excluir(id_, usuario),
    reativar=lambda id_: svc.reativar(id_, usuario),
    somente_leitura=somente_leitura,
).render()
