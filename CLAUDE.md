# SysAuto: ERP simplificado de uma corretora de veículos seminovos

## Projeto
Trabalho prático da disciplina **Sistemas de Informação e suas Tecnologias** (UFAPE, BCC, 2026.2, Prof. Assuero Ximenes). Enunciado: `docs/enunciado.pdf`.
- **1ª VA:** ERP com módulos integrados (Cadastro, Compras, Vendas, Estoque, Operacional, Financeiro, Autenticação), documentação técnica com MER.
- **2ª VA:** módulo de BI/dashboard dentro do mesmo app, lendo **apenas** dados gerados pelo ERP (proibido usar dados externos ou simulados no dashboard).
- Critérios do enunciado que guiam o projeto: nenhum módulo isolado; operações de um módulo impactam outros; histórico com timestamps; nada sobrescrito; volume de dados suficiente para análise temporal.

## Empresa
Corretora de veículos seminovos. **As regras detalhadas estão em `docs/regras-negocio.md` (RN-01 a RN-34). Leia antes de mexer em services ou no modelo de dados.**
- **Compras:** adquire veículos de particulares, à vista ou parcelado. Débitos do veículo (gravame, IPVA, multa) podem ser descontados do vendedor e viram contas a pagar.
- **Operacional (preparação):** serviços de mecânica, funilaria, estética, elétrica e documentação, feitos por fornecedor (gera conta a pagar ao concluir) ou equipe própria. Peças do estoque podem ser usadas no veículo. O veículo só fica `disponivel` sem serviço em aberto.
- **Vendas:** orçamento com validade (reserva o veículo) → aprovação. Vende veículos e acessórios, com pagamento misto: dinheiro, PIX, transferência, cartão, financiamento bancário (com retorno), parcelado próprio e troca. A troca é forma de pagamento e dá entrada do usado no estoque.
- **Estoque:** veículos (item único por placa/chassi; `cadastrado → em_preparacao → disponivel → reservado → vendido`) e acessórios/peças (quantidade e custo médio). Livro-razão único em `movimentacoes_estoque`.
- **Financeiro:** contas financeiras (caixa/banco), contas a pagar (compras, débitos, serviços, devoluções, despesas gerais), contas a receber (vendas, parcelas, financeira) e fluxo de caixa.
- **Custo do veículo** = aquisição + serviços concluídos + peças usadas, calculado em view. É a base da margem por veículo.
- **Fora do escopo:** consignação, comissão, juros/multa, garantia, conferência de caixa.

## Stack (obrigatória, sem alternativas)
- Python 3.12
- Streamlit (interface e navegação multipágina)
- PostgreSQL hospedado no Supabase (acesso via driver Postgres, SQL explícito)
- Login Google com `st.login()` / `st.user` / `st.logout()` nativos do Streamlit
- Deploy no Streamlit Community Cloud
- Código no GitHub

## Arquitetura
```
app.py              # ponto de entrada: exige login, monta a navegação (st.navigation)
pages/              # SÓ interface: formulários, tabelas, gráficos. Chama services/.
pages/_ui.py        #   componentes reutilizáveis (Crud: busca + tabela + diálogos, modo só consulta)
pages/admin/        #   telas de administração (usuários)
services/           # regras de negócio, validações e controle de transação
                    #   services/permissoes.py: matriz de acesso por perfil (RN-30)
repositories/       # SQL, uma área por entidade/agregado. Recebem a conexão/transação.
core/               # conexão com o banco, auth (usuário logado), config/secrets
db/migrations/      # SQL versionado: 001_xxx.sql, 002_xxx.sql... nunca editar um já aplicado
tests/services/     # pytest: regras puras (sem banco)
tests/integracao/   # pytest contra Postgres temporário (pgserver) + telas via streamlit AppTest
docs/               # enunciado, documentação técnica, MER
```
Fluxo de dependência: `pages → services → repositories → core`. Nunca o contrário, nunca pulando camada.

## Regras invioláveis
1. **Auditoria:** toda tabela/operação grava `created_at` (timestamptz, default `now()`) e `usuario_email` (e-mail de `st.user`, repassado pelo service). Sem exceção.
2. **Transações são imutáveis:** registros de compra, venda, movimentação de estoque, lançamento financeiro e serviço de preparação nunca recebem `DELETE` nem `UPDATE` de valores. Cancelamento = novo registro de estorno que referencia o original. Cadastros (clientes, fornecedores, acessórios...) podem ser editados e inativados, nunca apagados se já tiverem transações.
3. **Atomicidade:** operação que mexe em mais de uma tabela (ex.: venda → estoque → contas a receber) roda numa única transação de banco, aberta e confirmada no service. Falhou uma parte, desfaz tudo.
4. **Camadas:** páginas nunca acessam o banco direto, nem importam `repositories/` ou `core/db`. SQL só em `repositories/`.
5. **Data da operação ≠ auditoria:** toda transação tem `data_operacao` (data de negócio, usada pelo BI), separada de `created_at` (momento real da gravação). A carga histórica retroativa preenche só `data_operacao`.
6. **Dinheiro:** valores monetários em `NUMERIC(12,2)` no banco e `Decimal` no Python. Nunca `float`.
7. **Segredos:** só em `.streamlit/secrets.toml`, que está no `.gitignore`. No Community Cloud, configurados no painel de Secrets. Nunca em código, commit, log ou mensagem de erro.

## Comandos
```bash
# ambiente (Python 3.12 via uv; .python-version fixa a versão)
uv venv --python 3.12 && source .venv/bin/activate
uv pip install -r requirements-dev.txt

# segredos locais (copiar o modelo e preencher; passo a passo em docs/setup.md)
cp .streamlit/secrets.toml.example .streamlit/secrets.toml

# migrations no banco configurado (Supabase)
python -m core.migrate             # aplica pendentes
python -m core.migrate --status    # lista aplicadas/pendentes

# rodar o app
streamlit run app.py

# testes (sobem um Postgres temporário próprio; nunca tocam o Supabase)
pytest
pytest tests/services -q           # só regras puras, sem banco
```
Conexão: **Session pooler do Supabase, porta 5432**, usuário `postgres.<project-ref>`, `sslmode=require`. A conexão direta é só IPv6 e não funciona no Streamlit Cloud. `DATABASE_URL` no ambiente sobrepõe o `secrets.toml` (usado pelos testes).

## Padrões de código
- Service: valida e normaliza com `services/validacoes.py`, abre `with erros_do_banco(), transacao() as conn:` e chama os repositories. Erros para o usuário são `RegraNegocioError`.
- Excluir cadastro: `repositories/_base.excluir_ou_inativar` (DELETE em savepoint; se a FK recusar, inativa).
- Página: `usuario_atual().email` vai como `usuario_email` para o service; nunca importar `repositories` nem `core.db`.
- Página nova: entra no `MENU` do `app.py` com uma chave, e a chave entra na matriz de `services/permissoes.py`. Tela só de consulta para o perfil: `Crud(somente_leitura=not pode_editar(perfil, chave))`.
- Tabela nova: a migration que a cria também faz `ALTER TABLE ... ENABLE ROW LEVEL SECURITY` (fecha a API pública do Supabase; `tests/integracao/test_rls.py` confere).
- View nova: sempre `WITH (security_invoker = true)`, senão ela contorna o RLS (teste em `test_rls.py`).
- Saldo, custo e status de título nunca são gravados: vêm de views sobre o livro-razão. Livros-razão e históricos são imutáveis (trigger `impedir_alteracao`); correção por estorno (`estorno_de`). Movimentação e título apontam a origem por `origem` + `documento_id`.
- Operação que atravessa módulos: o service público abre a transação e chama as funções internas dos outros services (prefixo `_`, recebem `conn`), por exemplo `estoque._entrada` e `financeiro._lancar`.
- Toda operação aceita `data_operacao` (padrão hoje, nunca no futuro: `services._comum.data_operacao`).
- Migration já aplicada no Supabase nunca é editada: correção vai em uma nova (ex.: 004 ajusta a 003).

## Status
- [x] Esqueleto: `app.py` com login Google e navegação por módulo, conexão (`core/db.py`), migrations (`core/migrate.py`).
- [x] Migration 001: usuários, clientes, fornecedores, vendedores, marcas, modelos, veículos (+ histórico de status), acessórios.
- [x] CRUD com busca, exclusão ou inativação e reativação: clientes, fornecedores, vendedores, marcas/modelos, veículos, acessórios.
- [x] Testes: validações, integração com Postgres e smoke das telas.
- [x] Projeto Supabase criado (migrations 001 e 002 aplicadas) e OAuth Google configurado localmente.
- [x] Publicado no Streamlit Cloud: https://sysauto-odolvmx3bp9lckqmysehuc.streamlit.app/ (falta liberar o professor: `docs/setup.md`, passo 6).
- [x] Migration 002: RLS em todas as tabelas (aplicada no Supabase).
- [x] Tela de usuários (admin) e menu por perfil (RN-29, RN-30).
- [x] Compras (migrations 003 e 004): compra de veículo e de acessórios com rascunho, aprovação e cancelamento por estorno; livro-razão de estoque; contas financeiras; contas a pagar; telas de Compras, Contas financeiras e Contas a pagar; estoque com custo, dias, saldo, custo médio e ajuste de inventário. MER em `docs/mer.md`.
- [x] Preparação e Vendas (migration 005): serviços e peças no custo do veículo, liberação para venda; orçamento com reserva e sinal, pagamento misto (à vista, cartão, financiamento com retorno, parcelado, troca), aprovação e cancelamento por estorno, recibo HTML; contas a receber; RN-34 (abaixo do custo só admin).
- [x] Financeiro (migration 006): aporte/saldo inicial e transferência com extrato; baixa parcial de contas a pagar e a receber com estorno; despesas gerais (inclusive já pagas); fluxo de caixa realizado e previsto; teste de ponta a ponta e teste de arquitetura (títulos só pelos services, páginas sem banco). Os módulos da 1ª VA estão completos no código.
- [x] Documentação técnica da 1ª VA: `docs/documentacao_1VA.md` (pendência marcada com [CONFERIR]: carga histórica).
- [x] Pacote de entrega da 1ª VA: `README.md`, requirements com versões fixas, ZIP gerado com `git archive` (fora do git).
- [ ] Carga histórica (prompt 8).
