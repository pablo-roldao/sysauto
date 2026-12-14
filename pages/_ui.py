"""Componentes de interface reutilizáveis pelas telas de cadastro. Só interface:
quem acessa dados são as funções de services/ passadas como parâmetro."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any

import pandas as pd
import streamlit as st

from streamlit.errors import StreamlitPageNotFoundError

from core.auth import usuario_atual
from pages._rotas import ROTAS
from services.erros import RegraNegocioError
from services.permissoes import paginas_visiveis

MENSAGEM_EXCLUSAO = {
    "excluido": "Registro excluído.",
    "inativado": "Registro com movimentação: foi inativado em vez de excluído.",
}


def avisar(mensagem: str) -> None:
    """Guarda uma mensagem para mostrar depois do st.rerun()."""
    st.session_state["_aviso"] = mensagem


def proximo_passo(texto: str, pagina: str | None = None) -> None:
    """Guarda, para depois do st.rerun(), o resultado da operação e a próxima etapa (chave de
    pages/_rotas.py). A tela mostra os dois no topo, com um atalho para a etapa."""
    st.session_state["_proximo"] = (texto, pagina)


def mostrar_aviso() -> None:
    mensagem = st.session_state.pop("_aviso", None)
    if mensagem:
        st.toast(mensagem, icon=":material/check_circle:")
    proximo = st.session_state.pop("_proximo", None)
    if proximo:
        texto, pagina = proximo
        with st.container(border=True, horizontal=True, vertical_alignment="center"):
            st.success(texto, icon=":material/check_circle:", width="stretch")
            if pagina and pagina in paginas_visiveis(usuario_atual().perfil):
                atalho(pagina)


def atalho(pagina: str, rotulo: str | None = None) -> None:
    """Link para outra tela do menu (chave de pages/_rotas.py)."""
    caminho, titulo, icone = ROTAS[pagina]
    try:
        st.page_link(caminho, label=rotulo or f"Ir para {titulo}", icon=icone)
    except StreamlitPageNotFoundError:  # página aberta fora do app.py (testes): sem rota, sem atalho
        st.caption(rotulo or f"Ir para {titulo}")


def tabela_com_acoes(linhas: list[dict], acoes: list[str | None], chave: str, alt: str,
                     selecionavel: bool = False, column_config: dict | None = None,
                     rotulo: str = "Ação", estilo=None) -> tuple[int | None, int | None, str | None]:
    """Tabela com um botão de ação em cada linha (o rótulo vem de `acoes`; None = sem botão).
    `estilo` recebe o DataFrame e devolve um Styler (destaque de linhas).
    Devolve (linha selecionada, linha clicada, rótulo clicado). O clique fica na sessão em
    `{chave}_acao`, o que também permite acionar a ação pelos testes (AppTest)."""

    def ao_clicar() -> None:
        clique = st.session_state[f"{chave}_clique"]
        st.session_state[f"{chave}_acao"] = {"linha": clique.row, "rotulo": clique.label}

    df = pd.DataFrame(linhas)
    df.insert(0, rotulo, acoes)
    config = {rotulo: st.column_config.ButtonColumn(rotulo, key=f"{chave}_clique", on_click=ao_clicar, pinned=True),
              **(column_config or {})}
    evento = st.dataframe(estilo(df) if estilo else df, hide_index=True, column_config=config, key=f"{chave}_tabela", alt=alt,
                          **({"on_select": "rerun", "selection_mode": "single-row"} if selecionavel else {}))
    selecionada = None
    if selecionavel and evento.selection.rows and evento.selection.rows[0] < len(linhas):
        selecionada = evento.selection.rows[0]
    acao = st.session_state.pop(f"{chave}_acao", None)
    if acao and acao["linha"] < len(linhas):
        return selecionada, acao["linha"], acao["rotulo"]
    return selecionada, None, None


def formatar_documento(doc: str | None) -> str:
    doc = doc or ""
    if len(doc) == 11:
        return f"{doc[:3]}.{doc[3:6]}.{doc[6:9]}-{doc[9:]}"
    if len(doc) == 14:
        return f"{doc[:2]}.{doc[2:5]}.{doc[5:8]}/{doc[8:12]}-{doc[12:]}"
    return doc


def formatar_moeda(valor: Decimal | float | None) -> str:
    if valor is None:
        return ""
    texto = f"{Decimal(valor):,.2f}"
    return "R$ " + texto.replace(",", "X").replace(".", ",").replace("X", ".")


def formatar_data(valor) -> str:
    return valor.strftime("%d/%m/%Y") if valor else ""


def executar(acao: Callable[[], Any], sucesso: str | None = None) -> bool:
    """Roda uma ação de service mostrando o erro de regra de negócio na tela."""
    try:
        resultado = acao()
    except RegraNegocioError as erro:
        st.error(str(erro))
        return False
    avisar(MENSAGEM_EXCLUSAO.get(resultado, sucesso) if isinstance(resultado, str) else (sucesso or "Salvo."))
    return True


@dataclass
class Crud:
    """Tela padrão: busca, tabela com seleção, Novo/Editar/Excluir/Reativar em diálogo."""

    chave: str
    titulo: str
    colunas: dict[str, str]  # coluna do registro -> rótulo
    carregar: Callable[[str, bool], list[dict]]
    formulario: Callable[[dict | None], dict]  # desenha os campos e devolve os valores
    criar: Callable[[dict], Any]
    editar: Callable[[int, dict], Any]
    excluir: Callable[[int], str | None]
    reativar: Callable[[int], Any]
    descrever: Callable[[dict], str] = lambda r: r.get("nome", f"#{r['id']}")
    formatadores: dict[str, Callable[[Any], Any]] = field(default_factory=dict)
    config_colunas: dict[str, Any] = field(default_factory=dict)
    nome_singular: str = "registro"
    filtros_extras: Callable[[], None] | None = None
    somente_leitura: bool = False  # perfil só consulta (RN-30): esconde os botões de alteração
    rotulo_excluir: str = "Excluir"  # "Inativar" onde não há exclusão física
    detalhe: Callable[[dict], None] | None = None  # painel abaixo da tabela para a linha selecionada
    alt: str | None = None  # nome acessível da tabela

    def _dialogo_form(self, registro: dict | None) -> None:
        titulo = f"Editar {self.nome_singular}" if registro else f"Novo {self.nome_singular}"

        @st.dialog(titulo, width="large")
        def dialogo() -> None:
            dados = self.formulario(registro)
            if st.button("Salvar", type="primary", key=f"{self.chave}_salvar"):
                if registro:
                    ok = executar(lambda: self.editar(registro["id"], dados), f"{self.nome_singular.capitalize()} atualizado.")
                else:
                    ok = executar(lambda: self.criar(dados), f"{self.nome_singular.capitalize()} cadastrado.")
                if ok:
                    st.rerun()

        dialogo()

    def _dialogo_excluir(self, registro: dict) -> None:
        acao = self.rotulo_excluir
        exclusao_fisica = acao == "Excluir"

        @st.dialog(f"{acao} {self.nome_singular}")
        def dialogo() -> None:
            st.write(f"{acao} **{self.descrever(registro)}**?")
            if exclusao_fisica:
                st.caption("Se houver movimentação vinculada, o registro será inativado em vez de excluído.")
            else:
                st.caption("O registro fica inativo e pode ser reativado depois.")
            c1, c2 = st.columns(2)
            sucesso = None if exclusao_fisica else f"{self.nome_singular.capitalize()} inativado."
            if c1.button("Confirmar", type="primary", key=f"{self.chave}_conf_excluir", width="stretch"):
                if executar(lambda: self.excluir(registro["id"]), sucesso):
                    st.rerun()
            if c2.button("Cancelar", key=f"{self.chave}_canc_excluir", width="stretch"):
                st.rerun()

        dialogo()

    def _tabela(self, registros: list[dict]) -> dict | None:
        if not registros:
            st.info("Nenhum registro encontrado.")
            return None
        linhas = []
        for r in registros:
            linha = {}
            for coluna, rotulo in self.colunas.items():
                valor = r.get(coluna)
                formatador = self.formatadores.get(coluna)
                linha[rotulo] = formatador(valor) if formatador else valor
            linha["Ativo"] = "Sim" if r.get("ativo", True) else "Não"
            linhas.append(linha)
        evento = st.dataframe(
            pd.DataFrame(linhas),
            hide_index=True,
            width="stretch",
            on_select="rerun",
            selection_mode="single-row",
            key=f"{self.chave}_tabela",
            column_config=self.config_colunas,
            alt=self.alt or f"Lista de {self.titulo.lower()}",
        )
        selecionadas = evento.selection.rows
        return registros[selecionadas[0]] if selecionadas else None

    def render(self) -> None:
        mostrar_aviso()
        st.title(self.titulo)
        c_busca, c_inativos = st.columns([4, 1], vertical_alignment="bottom")
        busca = c_busca.text_input("Buscar", key=f"{self.chave}_busca", placeholder="Digite para filtrar")
        inativos = c_inativos.toggle("Mostrar inativos", key=f"{self.chave}_inativos")
        if self.filtros_extras:
            self.filtros_extras()

        try:
            registros = self.carregar(busca, inativos)
        except RegraNegocioError as erro:
            st.error(str(erro))
            return

        if self.somente_leitura:
            selecionado = self._tabela(registros)
            st.caption(f"{len(registros)} registro(s). Seu perfil tem acesso só de consulta a esta tela.")
            if self.detalhe and selecionado:
                self.detalhe(selecionado)
            return

        b1, b2, b3, b4, _ = st.columns([1, 1, 1, 1, 4])
        novo = b1.button("Novo", icon=":material/add:", key=f"{self.chave}_novo", width="stretch")
        selecionado = self._tabela(registros)
        st.caption(f"{len(registros)} registro(s). Selecione uma linha para editar, excluir ou reativar.")

        editar = b2.button("Editar", icon=":material/edit:", key=f"{self.chave}_editar",
                           disabled=selecionado is None, width="stretch")
        icone_excluir = ":material/delete:" if self.rotulo_excluir == "Excluir" else ":material/block:"
        excluir = b3.button(self.rotulo_excluir, icon=icone_excluir, key=f"{self.chave}_excluir",
                            disabled=selecionado is None or not selecionado.get("ativo", True),
                            width="stretch")
        reativar = b4.button("Reativar", icon=":material/restore:", key=f"{self.chave}_reativar",
                             disabled=selecionado is None or selecionado.get("ativo", True),
                             width="stretch")

        if self.detalhe and selecionado:
            self.detalhe(selecionado)

        if novo:
            self._dialogo_form(None)
        elif editar and selecionado:
            self._dialogo_form(selecionado)
        elif excluir and selecionado:
            self._dialogo_excluir(selecionado)
        elif reativar and selecionado:
            if executar(lambda: self.reativar(selecionado["id"]), f"{self.nome_singular.capitalize()} reativado."):
                st.rerun()


def selecionar_opcao(rotulo: str, opcoes: dict[str, str], atual: str | None, chave: str) -> str:
    """selectbox que mostra rótulos amigáveis e devolve o código."""
    codigos = list(opcoes)
    indice = codigos.index(atual) if atual in codigos else 0
    return st.selectbox(rotulo, codigos, index=indice, format_func=opcoes.get, key=chave)


UFS_LISTA = ["", "AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO", "MA", "MT", "MS", "MG", "PA",
             "PB", "PR", "PE", "PI", "RJ", "RN", "RS", "RO", "RR", "SC", "SP", "SE", "TO"]


def campos_contato(registro: dict | None, chave: str) -> dict:
    r = registro or {}
    c1, c2 = st.columns(2)
    telefone = c1.text_input("Telefone", r.get("telefone") or "", key=f"{chave}_tel")
    email = c2.text_input("E-mail", r.get("email") or "", key=f"{chave}_email")
    c3, c4 = st.columns([3, 1])
    cidade = c3.text_input("Cidade", r.get("cidade") or "", key=f"{chave}_cidade")
    uf_atual = r.get("uf") or ""
    uf = c4.selectbox("UF", UFS_LISTA, index=UFS_LISTA.index(uf_atual) if uf_atual in UFS_LISTA else 0,
                      key=f"{chave}_uf")
    return {"telefone": telefone, "email": email, "cidade": cidade, "uf": uf}


# ---------------------------------------------------------------- tabelas e editores


def registros_editor(df: pd.DataFrame) -> list[dict]:
    """Linhas do data_editor como dicts, com vazios (NaN/NaT) como None."""
    return df.astype(object).where(pd.notna(df), None).to_dict("records")


def decimal_ou_zero(valor) -> Decimal:
    try:
        return Decimal(str(valor)) if valor not in (None, "") else Decimal("0")
    except InvalidOperation:
        return Decimal("0")


def tabela_simples(linhas: list[dict], alt: str) -> None:
    if linhas:
        st.dataframe(pd.DataFrame(linhas), hide_index=True, alt=alt)
    else:
        st.caption("Nada registrado.")
