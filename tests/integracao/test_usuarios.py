"""Administração de usuários (RN-29, RN-30)."""

import pytest

from services import usuarios
from services.erros import RegraNegocioError

ADMIN = "chefe@loja.com"


@pytest.fixture
def admin_id():
    return usuarios.autorizar(ADMIN, "Chefe", admins={ADMIN})["id"]


def novo(email="ana@loja.com", perfil="vendedor", nome="Ana"):
    return {"email": email, "nome": nome, "perfil": perfil}


def test_admin_cria_usuario_com_auditoria(conn, admin_id):
    id_ = usuarios.criar(novo(email="  Ana@Loja.COM "), ADMIN)
    linha = conn.execute("SELECT * FROM usuarios WHERE id = %s", (id_,)).fetchone()
    assert linha["email"] == "ana@loja.com"
    assert linha["perfil"] == "vendedor" and linha["ativo"]
    assert linha["usuario_email"] == ADMIN and linha["created_at"] is not None
    assert usuarios.autorizar("ana@loja.com", "Ana", admins=set())["id"] == id_


def test_nao_admin_e_barrado(admin_id):
    id_ = usuarios.criar(novo(), ADMIN)
    vendedor = "ana@loja.com"
    with pytest.raises(RegraNegocioError, match="Apenas administradores"):
        usuarios.criar(novo(email="bia@loja.com"), vendedor)
    with pytest.raises(RegraNegocioError, match="Apenas administradores"):
        usuarios.editar(id_, novo(perfil="admin"), vendedor)
    with pytest.raises(RegraNegocioError, match="Apenas administradores"):
        usuarios.inativar(admin_id, vendedor)
    with pytest.raises(RegraNegocioError, match="Apenas administradores"):
        usuarios.reativar(id_, "desconhecido@x.com")


def test_admin_inativo_perde_poder(admin_id):
    outro = usuarios.criar(novo(email="admin2@loja.com", perfil="admin"), ADMIN)
    usuarios.inativar(outro, ADMIN)
    with pytest.raises(RegraNegocioError, match="Apenas administradores"):
        usuarios.criar(novo(), "admin2@loja.com")


@pytest.mark.parametrize("dados, erro", [
    (novo(email=""), "E-mail é obrigatório"),
    (novo(email="sem-arroba"), "E-mail inválido"),
    (novo(nome=" "), "Nome é obrigatório"),
    (novo(perfil="gerente"), "Perfil inválido"),
])
def test_validacoes(admin_id, dados, erro):
    with pytest.raises(RegraNegocioError, match=erro):
        usuarios.criar(dados, ADMIN)


def test_email_duplicado(admin_id):
    usuarios.criar(novo(), ADMIN)
    with pytest.raises(RegraNegocioError, match="Já existe um usuário"):
        usuarios.criar(novo(email="ANA@loja.com"), ADMIN)


def test_admin_nao_inativa_nem_rebaixa_a_si_mesmo(admin_id):
    usuarios.criar(novo(email="admin2@loja.com", perfil="admin"), ADMIN)
    with pytest.raises(RegraNegocioError, match="próprio usuário"):
        usuarios.inativar(admin_id, ADMIN)
    with pytest.raises(RegraNegocioError, match="próprio perfil"):
        usuarios.editar(admin_id, novo(email=ADMIN, perfil="vendedor"), ADMIN)
    with pytest.raises(RegraNegocioError, match="próprio e-mail"):
        usuarios.editar(admin_id, novo(email="outro@loja.com", perfil="admin"), ADMIN)
    usuarios.editar(admin_id, novo(email=ADMIN, nome="Chefe Novo", perfil="admin"), ADMIN)  # nome pode


def test_admin_rebaixa_e_inativa_outro_admin(conn, admin_id):
    outro = usuarios.criar(novo(email="admin2@loja.com", perfil="admin"), ADMIN)
    usuarios.editar(outro, novo(email="admin2@loja.com", perfil="financeiro"), ADMIN)
    usuarios.editar(outro, novo(email="admin2@loja.com", perfil="admin"), ADMIN)
    usuarios.inativar(outro, ADMIN)
    admins = conn.execute("SELECT count(*) AS n FROM usuarios WHERE perfil = 'admin' AND ativo").fetchone()["n"]
    assert admins == 1


def test_trava_do_ultimo_admin(admin_id):
    """Pelo service, quem opera é sempre um admin ativo diferente do alvo, então a trava
    é uma segunda barreira (ex.: concorrência). Aqui ela é exercitada diretamente."""
    from core.db import transacao

    with transacao() as conn:
        with pytest.raises(RegraNegocioError, match="pelo menos um administrador"):
            usuarios._garantir_outro_admin(conn, admin_id)
        usuarios._garantir_outro_admin(conn, admin_id + 999)  # outro alvo: o chefe continua


def test_inativado_e_barrado_e_reativado_volta(admin_id):
    id_ = usuarios.criar(novo(), ADMIN)
    usuarios.inativar(id_, ADMIN)
    assert usuarios.autorizar("ana@loja.com", "Ana", admins=set()) is None
    assert [u["email"] for u in usuarios.listar()] == [ADMIN]
    assert {u["email"] for u in usuarios.listar(incluir_inativos=True)} == {ADMIN, "ana@loja.com"}
    usuarios.reativar(id_, ADMIN)
    assert usuarios.autorizar("ana@loja.com", "Ana", admins=set())["id"] == id_


def test_busca(admin_id):
    usuarios.criar(novo(), ADMIN)
    usuarios.criar(novo(email="bia@loja.com", nome="Beatriz", perfil="financeiro"), ADMIN)
    assert [u["nome"] for u in usuarios.listar("financeiro")] == ["Beatriz"]
