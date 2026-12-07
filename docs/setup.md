# Configuração do SysAuto: Supabase, Google OAuth e Streamlit Cloud

Nesta ordem: banco (Supabase) → login (Google) → rodar localmente → publicar (Streamlit Community Cloud).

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
   - Troque `[YOUR-PASSWORD]` pela senha do banco. Se a senha tiver `@ # & ? /` ou espaço, use percent-encoding (`@` → `%40`, `#` → `%23`).
   - Acrescente `?sslmode=require` no final.

## 2. Login com Google
1. Em https://console.cloud.google.com crie um projeto, ou use um existente.
2. Vá em **APIs e serviços → Tela de consentimento OAuth** (Google Auth Platform):
   - tipo **Externo**;
   - preencha nome do app e e-mail de suporte;
   - em **Público-alvo / Usuários de teste**, adicione os e-mails que vão entrar enquanto o app estiver em modo "Teste".
3. Vá em **Credenciais → Criar credenciais → ID do cliente OAuth**:
   - tipo **Aplicativo da Web**;
   - em **URIs de redirecionamento autorizados**, adicione:
     - `http://localhost:8501/oauth2callback`
     - `https://<nome-do-seu-app>.streamlit.app/oauth2callback` (depois do passo 5, quando souber a URL)
4. Copie o **Client ID** e o **Client secret**.

## 3. secrets.toml local
```bash
cp .streamlit/secrets.toml.example .streamlit/secrets.toml
python -c "import secrets; print(secrets.token_hex(32))"   # valor para cookie_secret
```
Preencha:
- `[database] url` com a string do passo 1;
- `[app] admin_emails` com o seu e-mail Google;
- `[auth]` com o Client ID, o Client secret e o `cookie_secret`.

O arquivo está no `.gitignore` e **nunca** vai para o GitHub.

## 4. Rodar localmente
```bash
uv venv --python 3.12 && source .venv/bin/activate
uv pip install -r requirements-dev.txt
python -m core.migrate          # cria as tabelas no Supabase
streamlit run app.py            # http://localhost:8501
```
Entre com o e-mail listado em `admin_emails`: ele é criado como administrador no primeiro login.

## 5. Publicar no Streamlit Community Cloud
1. Suba o código para um repositório no GitHub. Confira que `.streamlit/secrets.toml` **não** aparece no `git status`.
2. Em https://share.streamlit.io:
   - **Create app** → escolha o repositório, o branch `main` e o arquivo `app.py`;
   - em **Advanced settings**, selecione **Python 3.12**;
   - cole o conteúdo do seu `secrets.toml` em **Secrets**, trocando `redirect_uri` por `https://<nome-do-seu-app>.streamlit.app/oauth2callback`.
3. Adicione essa mesma URI no OAuth Client do Google (passo 2.3).
4. Para liberar o professor sem tirar o app do modo "Teste" no Google, adicione o e-mail dele como usuário de teste no OAuth. Depois cadastre-o na tabela `usuarios`; a tela de usuários virá numa próxima etapa.
