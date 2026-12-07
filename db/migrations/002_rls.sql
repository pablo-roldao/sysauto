-- 002: liga o Row Level Security em todas as tabelas do schema public.
--
-- Por quê: o Supabase expõe o schema public pela API REST/GraphQL (PostgREST) aos papéis
-- anon e authenticated, cuja chave é pública. Com RLS ligado e nenhuma política, esses
-- papéis não leem nem gravam nada: a API fica fechada.
--
-- O app não é afetado: conecta como postgres, dono das tabelas e com BYPASSRLS. Por isso
-- não se usa FORCE ROW LEVEL SECURITY. Toda tabela criada em migrations futuras precisa
-- do seu próprio ALTER TABLE ... ENABLE ROW LEVEL SECURITY (tests/integracao/test_rls.py confere).
DO $$
DECLARE
    tabela record;
BEGIN
    FOR tabela IN SELECT tablename FROM pg_tables WHERE schemaname = 'public' LOOP
        EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', tabela.tablename);
    END LOOP;
END $$;
