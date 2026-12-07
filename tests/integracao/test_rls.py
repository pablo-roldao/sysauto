"""RLS ligado em todas as tabelas do public (migration 002): fecha a API pública do Supabase."""


def test_todas_as_tabelas_tem_rls(conn):
    sem_rls = [r["tablename"] for r in conn.execute(
        "SELECT tablename FROM pg_tables WHERE schemaname = 'public' AND NOT rowsecurity ORDER BY 1"
    )]
    assert sem_rls == [], f"Tabelas sem RLS (ligue na migration): {sem_rls}"


def test_papel_sem_bypass_nao_le_nada(conn):
    """Simula o papel anon do Supabase: com RLS e sem políticas, vê 0 linhas."""
    conn.execute("INSERT INTO marcas (nome, usuario_email) VALUES ('Fiat', 't@t.com')")
    conn.execute("DROP ROLE IF EXISTS anon_teste")
    conn.execute("CREATE ROLE anon_teste NOLOGIN")
    conn.execute("GRANT SELECT ON marcas TO anon_teste")
    try:
        with conn.transaction():
            conn.execute("SET LOCAL ROLE anon_teste")
            assert conn.execute("SELECT count(*) AS n FROM marcas").fetchone()["n"] == 0
        assert conn.execute("SELECT count(*) AS n FROM marcas").fetchone()["n"] == 1
    finally:
        conn.execute("REVOKE ALL ON marcas FROM anon_teste")
        conn.execute("DROP ROLE anon_teste")


def test_views_respeitam_rls_de_quem_consulta(conn):
    """View sem security_invoker roda como o dono e reabriria a API pública do Supabase."""
    sem_invoker = [r["relname"] for r in conn.execute(
        """SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = 'public' AND c.relkind = 'v'
              AND NOT coalesce('security_invoker=true' = ANY(c.reloptions), false)
            ORDER BY 1""")]
    assert sem_invoker == [], f"Views sem security_invoker: {sem_invoker}"
