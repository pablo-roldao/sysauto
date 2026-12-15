# SysAuto

ERP simplificado de uma corretora de veículos seminovos, feito para a disciplina Sistemas de Informação e suas Tecnologias (UFAPE, BCC, 2026.2). Registra o ciclo do carro (compra de particular, preparação, venda com troca ou financiamento) e o financeiro que cada etapa gera, com histórico datado para o dashboard da 2ª VA.

**Autor:** Pablo Roldão Pereira Santos

**App publicado:** https://sysauto-odolvmx3bp9lckqmysehuc.streamlit.app/

O acesso é por conta Google, e só entra quem um administrador cadastrou (veja [Primeiro acesso](#primeiro-acesso)).

## Módulos

| Módulo | O que faz | Telas |
|---|---|---|
| Cadastros | Clientes, fornecedores, vendedores, marcas e modelos | Clientes, Fornecedores, Vendedores, Marcas e modelos |
| Compras | Compra de veículo ou acessórios num formulário só, à vista ou parcelada, com débitos do veículo | Compras |
| Estoque | Veículo como item único com status e histórico; acessórios com saldo e custo médio | Veículos, Acessórios e peças |
| Preparação | Passos até a liberação para venda: serviços de oficina, estética e documentação, peças aplicadas, custo total do veículo | Preparação |
| Vendas | Venda fechada num formulário só ou orçamento com reserva e sinal, pagamento misto, troca, cancelamento e recibo | Vendas |
| Financeiro | Caixa e bancos, contas a pagar e a receber com baixas, despesas, fluxo de caixa | Contas financeiras, Contas a pagar, Contas a receber, Despesas, Fluxo de caixa |
| Início e acesso | Pendências do perfil com atalho para cada tela e primeiros passos; login Google, perfis (admin, vendedor, financeiro, preparação) e cadastro de usuários | Início, Usuários |

A descrição completa está em [`docs/documentacao_1VA.md`](docs/documentacao_1VA.md). O modelo de dados está em [`docs/mer.md`](docs/mer.md) e as regras de negócio (RN-01 a RN-34) em [`docs/regras-negocio.md`](docs/regras-negocio.md).

## Pré-requisitos

- Python 3.12 (o arquivo `.python-version` fixa a versão; o [uv](https://docs.astral.sh/uv/) instala se faltar).
- Um projeto no [Supabase](https://supabase.com) (PostgreSQL).
- Um OAuth Client do Google, do tipo "Aplicativo da Web", com a URI de redirecionamento `http://localhost:8501/oauth2callback`.

O passo a passo de cada um, com os caminhos nos painéis, está em [`docs/setup.md`](docs/setup.md).

## Instalação

```bash
uv venv --python 3.12 && source .venv/bin/activate
uv pip install -r requirements.txt        # ou requirements-dev.txt, para rodar os testes
```

Sem o uv, `python3.12 -m venv .venv` e `pip install -r requirements.txt` também funcionam.

## Segredos: `.streamlit/secrets.toml`

```bash
cp .streamlit/secrets.toml.example .streamlit/secrets.toml
```

Preencha as três seções do arquivo copiado:

- `[database] url`: a connection string do Supabase em **Connect → Session pooler** (porta 5432, usuário `postgres.<project-ref>`), com a senha do banco no lugar de `[YOUR-PASSWORD]` e `?sslmode=require` no final. A conexão direta do Supabase é só IPv6 e não funciona no Streamlit Cloud.
- `[app] admin_emails`: o seu e-mail Google, que vira administrador no primeiro login.
- `[auth]`: `client_id` e `client_secret` do OAuth Client, um `cookie_secret` aleatório (gere com `python -c "import secrets; print(secrets.token_hex(32))"`) e o `redirect_uri` local.

O `secrets.toml` está no `.gitignore` e nunca deve ser versionado. No Streamlit Community Cloud, o mesmo conteúdo vai em **App settings → Secrets**, com o `redirect_uri` trocado pela URL pública.

## Criar o banco

```bash
python -m core.migrate            # aplica as migrations pendentes (db/migrations/001 a 006)
python -m core.migrate --status   # lista as aplicadas e as pendentes
```

As migrations criam as tabelas, as views e os triggers, e ligam o RLS em todas as tabelas. Uma migration já aplicada nunca é editada: correções vão numa nova.

## Rodar

```bash
streamlit run app.py              # http://localhost:8501
```

### Primeiro acesso

1. Entre com o e-mail que está em `[app] admin_emails`. No primeiro login ele é criado como administrador (RN-29).
2. Em **Administração → Usuários → Novo**, cadastre os demais usuários com e-mail Google, nome e perfil. O perfil define as telas que cada um vê e edita (RN-30).
3. Enquanto o OAuth Client estiver em modo "Teste" no Google, cada e-mail também precisa estar na lista de usuários de teste da tela de consentimento ([`docs/setup.md`](docs/setup.md), seção 6).

### Dados de demonstração

Para testar o sistema sem começar do zero, o script `scripts/seed_demo.py` carrega um cenário fictício pelos próprios services, com as mesmas regras e transações do uso real:

```bash
python -m scripts.seed_demo              # confere o banco e mostra o que será criado, sem gravar
python -m scripts.seed_demo --confirmar  # grava
```

O cenário deixa cada tela pronta para agir:

- três carros em preparação sem serviço aberto (Mobi, Tracker e Creta), prontos para "Liberar para venda";
- serviços a fazer e em andamento (Gol 2014 e T-Cross);
- carros disponíveis (HB20 e Polo) para uma nova venda;
- um orçamento aberto com sinal (Corolla), com o botão "Fechar venda" na linha;
- duas vendas aprovadas, com financiamento, troca e parcelado;
- contas a pagar e a receber em aberto para baixar, e um fluxo de caixa com realizado e previsto.

As datas são relativas ao dia da carga, nos 45 dias anteriores. Todos os registros têm `usuario_email = demonstracao@sysauto.invalid`, e as compras e vendas têm a observação "Dados de demonstração", para que o BI da 2ª VA possa excluí-los.

Compras gravadas como rascunho por versões anteriores do sistema podem ser aprovadas pelo script `scripts/aprovar_rascunhos.py`, que também passa pelos services:

```bash
python -m scripts.aprovar_rascunhos              # lista as compras em rascunho, sem gravar
python -m scripts.aprovar_rascunhos --confirmar  # aprova cada uma
python -m scripts.aprovar_rascunhos --recusar 7 --motivo "Rascunho de teste" --confirmar  # recusa a #7, sem efeitos
```

Na tela de Compras, o botão "Aprovar" da linha de um rascunho antigo também oferece a recusa.

O script grava no banco configurado (`DATABASE_URL` ou o `secrets.toml`) e roda uma vez só. Antes de gravar, ele confere se os dados já foram carregados ou se algum documento, placa, código ou conta do cenário já existe; se houver conflito, não grava nada. Como as transações são imutáveis, a carga não pode ser apagada depois.

### Banco sempre ativo

O Supabase gratuito pausa projetos sem atividade. O workflow [`.github/workflows/manter-banco-ativo.yml`](.github/workflows/manter-banco-ativo.yml) roda todo dia no GitHub Actions e faz consultas de leitura no banco (`python -m core.manter_ativo`), sem intervenção manual. Ele precisa do segredo `DATABASE_URL` no repositório ([`docs/setup.md`](docs/setup.md), seção 7).

## Testes

```bash
uv pip install -r requirements-dev.txt
pytest                            # suíte completa
pytest tests/services -q          # só as regras puras, sem banco
```

Os testes de integração sobem um PostgreSQL temporário próprio (pgserver) e nunca tocam o Supabase. A suíte cobre as regras de cada módulo, um fluxo de ponta a ponta (compra → preparação → venda → baixas), RLS, regras de arquitetura, as telas (com `streamlit.testing`) e o cenário de demonstração.

## Estrutura

```
app.py              ponto de entrada: exige login e monta o menu por perfil
pages/              telas (só interface; chamam services/)
services/           regras de negócio, validações e transações
repositories/       SQL, um arquivo por área
core/               conexão com o banco, autenticação, configuração, migrations
scripts/            dados de demonstração (seed_demo.py) e aprovação de rascunhos antigos
db/migrations/      scripts SQL versionados (001 a 006)
tests/services/     testes das regras puras
tests/integracao/   testes com PostgreSQL temporário e testes das telas
docs/               enunciado, documentação técnica, MER, regras de negócio, setup
.streamlit/         config.toml e o modelo secrets.toml.example
.github/workflows/  rotina diária que mantém o banco do Supabase ativo
```

A dependência entre camadas é sempre `pages → services → repositories → core`.
