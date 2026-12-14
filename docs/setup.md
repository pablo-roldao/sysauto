# Configuração do SysAuto: Supabase, Google OAuth e Streamlit Cloud

Nesta ordem: banco (Supabase) → login (Google) → rodar localmente → publicar (Streamlit Community Cloud) → liberar usuários.

## 1. Banco no Supabase
1. Crie um projeto em https://supabase.com/dashboard.
   - Anote a **senha do banco** definida na criação.
   - Escolha a região mais próxima, por exemplo South America (São Paulo).
2. No painel do projeto, clique em **Connect** (topo da página) → aba **Connection string** → **Session pooler**.
   - Use o *Session pooler*, porta **5432**. É IPv4 em todos os planos, e é o que funciona no Streamlit Community Cloud.
   - A *Direct connection* (`db.<ref>.supabase.co`) é só IPv6 e falha no Cloud.
   - O *Transaction pooler* (porta 6543) é para serverless.
3. Copie a string. Ela tem o formato
   `postgresql://postgres.<project-ref>:[YOUR-PASSWORD]@aws-<n>-<regiao>.pooler.supabase.com:5432/postgres`
   - Copie o host exatamente como aparece: o `<n>` é o índice do cluster e não dá para deduzir.
   - Troque `[YOUR-PASSWORD]` pela senha do banco. Caracteres especiais da senha precisam de percent-encoding: `@` → `%40`, `#` → `%23`, `^` → `%5E`, `*` → `%2A`, `!` → `%21`, `/` → `%2F`, espaço → `%20`.
   - Acrescente `?sslmode=require` no final.
4. Se a senha já foi exposta (num chat, print ou commit), troque em **Project Settings → Database → Reset database password** e atualize a URL.

## 2. Login com Google
1. Em https://console.cloud.google.com crie um projeto, ou use um existente.
2. Vá em **Google Auth Platform** (APIs e serviços → Tela de consentimento OAuth):
   - tipo **Externo**;
   - preencha nome do app e e-mail de suporte;
   - em **Público-alvo → Usuários de teste**, adicione **todos** os e-mails que vão entrar enquanto o app estiver em modo "Teste": o seu, o do professor e os de quem for testar. Quem não estiver na lista é barrado pelo próprio Google, antes de chegar ao app.
3. Vá em **Clientes → Criar cliente** (Credenciais → ID do cliente OAuth):
   - tipo **Aplicativo da Web**;
   - em **URIs de redirecionamento autorizados**, adicione as duas de uma vez:
     - `http://localhost:8501/oauth2callback`
     - `https://<nome-do-seu-app>.streamlit.app/oauth2callback`

     Escolha agora o nome do app, que será a App URL do passo 5. Ele precisa ser único em todo o `streamlit.app`, por exemplo `sysauto-ufape`. A URI tem que bater exatamente: `https`, sem barra no final.
4. Copie o **Client ID** e o **Client secret**.

## 3. secrets.toml local
```bash
cp .streamlit/secrets.toml.example .streamlit/secrets.toml
python -c "import secrets; print(secrets.token_hex(32))"   # valor para cookie_secret
```
Preencha:
- `[database] url` com a string do passo 1;
- `[app] admin_emails` com o seu e-mail Google;
- `[auth]` com o Client ID, o Client secret e o `cookie_secret`. O `redirect_uri` local é `http://localhost:8501/oauth2callback`.

O arquivo está no `.gitignore` e **nunca** vai para o GitHub.

## 4. Rodar localmente
```bash
uv venv --python 3.12 && source .venv/bin/activate
uv pip install -r requirements-dev.txt
python -m core.migrate          # cria as tabelas e liga o RLS (migrations 001, 002...)
python -m core.migrate --status # confere o que foi aplicado
streamlit run app.py            # http://localhost:8501
```
Entre com o e-mail listado em `admin_emails`: ele é criado como administrador no primeiro login.

Opcional: `python -m scripts.seed_demo` confere o banco e mostra o cenário de demonstração; com `--confirmar`, grava. Rode uma vez só, no banco em que o professor vai testar (detalhes no README, seção "Dados de demonstração").

O RLS (migration 002) fecha as tabelas para a API pública do Supabase (chave `anon`). O app e o Table Editor do Supabase não são afetados, porque conectam como `postgres`.

## 5. Publicar no Streamlit Community Cloud
1. Suba o código para um repositório no GitHub. Confira que `.streamlit/secrets.toml` **não** aparece no `git status`.
2. Em https://share.streamlit.io → **Create app** → **Deploy a public app from GitHub**:
   - **Repository** `<usuario>/sysauto`, **Branch** `main`, **Main file path** `app.py`;
   - **App URL**: o mesmo nome usado na URI do passo 2.3;
   - **Advanced settings** → Python **3.12**;
   - **Secrets**: cole o conteúdo do seu `secrets.toml`, trocando só `redirect_uri` por `https://<nome-do-seu-app>.streamlit.app/oauth2callback`.
3. **Se o botão Deploy não habilitar**, algum campo está inválido e há uma mensagem em vermelho embaixo dele:
   - *Repositório privado sem acesso:* avatar → **Settings → Linked accounts → GitHub**, reconectar autorizando repositórios privados. Se for organização, libere também em GitHub → Settings → Applications → Streamlit.
   - *App URL em uso ou inválida:* use outro nome, só com letras minúsculas, números e hífen. Se mudar o nome, ajuste a URI no Google (passo 2.3).
   - *Main file path* diferente de `app.py`.
   - *Secrets com TOML inválido:* apague o conteúdo e veja se o botão habilita. Os segredos podem ser colados depois, em **App settings → Secrets**.
4. Depois do deploy, abra a URL e entre com o e-mail de `admin_emails`. O banco é o mesmo do ambiente local, então quem já existe localmente já existe no Cloud.

## 6. Liberar outros usuários (inclusive o professor)
O acesso precisa ser liberado em **dois** lugares:
1. **Google:** o e-mail na lista de **Usuários de teste** do OAuth (passo 2.2), enquanto o app estiver em modo "Teste".
2. **App:** como admin, em **Administração → Usuários → Novo**, cadastre o e-mail Google, o nome e o perfil (admin, vendedor, financeiro ou preparação; ver RN-30 em `docs/regras-negocio.md`).

## 7. Manter o banco ativo (GitHub Actions)
No plano gratuito, o Supabase pausa o projeto depois de alguns dias sem atividade. O workflow `.github/workflows/manter-banco-ativo.yml` evita isso:
- **Quando roda:** todo dia às 9h UTC (6h em Brasília), sem intervenção manual. Também dá para disparar à mão.
- **O que faz:** roda `python -m core.manter_ativo`, que conecta no banco e faz consultas de leitura em tabelas do ERP (`usuarios`, `veiculos`, `vendas`, `movimentacoes_financeiras`). Não grava nada.
- **Agendamento sempre ligado:** o GitHub desliga workflows agendados depois de 60 dias sem commits no repositório. O último passo do workflow reativa o próprio agendamento a cada execução, e assim esse prazo nunca vence.

Configuração, uma vez só:
1. No GitHub, em **Settings → Secrets and variables → Actions → New repository secret**, crie o segredo `DATABASE_URL` com a mesma connection string do Session pooler usada no `secrets.toml` (porta 5432, `?sslmode=require`). Pelo terminal, `gh secret set DATABASE_URL` pede o valor sem mostrá-lo.
2. Teste: aba **Actions → Manter banco ativo → Run workflow**. A execução deve ficar verde, e o passo "Consultar o banco" deve mostrar uma linha `Banco ativo em ...` com as contagens.
3. O histórico das execuções fica na mesma aba. Se uma execução falhar, o GitHub avisa por e-mail. O log mostra só o tipo do erro, nunca a URL ou a senha.

Para rodar a mesma verificação localmente: `python -m core.manter_ativo` (usa o `secrets.toml`, ou `DATABASE_URL` se estiver definida).
