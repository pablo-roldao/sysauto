# Projeto SI 2026.2 — Resumo, cronograma e prompts

Nov 16, 2026 · @Pablo Roldão

> **Atualizado em 07/12:** o dia 1 e os prompts 3 (usuários, perfis, RLS), 4 (Compras), 5 (Preparação e Vendas) e 6 (Financeiro) estão concluídos: os módulos da 1ª VA estão completos no código. A documentação técnica (prompt 7) está em `docs/documentacao_1VA.md`. Próximo: prompt 7b (pacote de entrega). As regras de negócio detalhadas estão em `docs/regras-negocio.md` (RN-01 a RN-34). Quando este plano e as RN divergirem, **valem as RN**.

## Resumo da atividade

Um único sistema, construído em duas etapas: um ERP simplificado até **08/12** (1ª VA) e um módulo de BI dentro dele até **23/02** (2ª VA). Cada VA vale 10 pontos: 8 do projeto e 2 dos exercícios da disciplina.

**Stack obrigatória:** Python + Streamlit, PostgreSQL hospedado no Supabase, login com conta Google, publicação no Streamlit Community Cloud (URL pública) e código no GitHub. A arquitetura de pastas é livre, desde que separe dados, regras de negócio e interface.

**Você escolhe a empresa.** A partir dela, identifica os processos e os transforma nos módulos abaixo, todos integrados.

| Módulo | O que faz | Tem que impactar |
| --- | --- | --- |
| Cadastro | Entidades base (clientes, fornecedores, produtos etc.) com CRUD | Base de todos os módulos |
| Compras | Aquisições e fornecedores | Estoque e contas a pagar |
| Vendas | Orçamento, pedido, faturamento, comprovante, histórico | Estoque e contas a receber, automaticamente |
| Estoque | Entradas, saídas, saldo, inventário | Recebe de compras, vendas e operacional |
| Operacional | A atividade principal da empresa | Consome cadastros, gera impacto financeiro |
| Financeiro | A pagar, a receber, fluxo de caixa, receitas e despesas | Consolida tudo que os outros geram |
| Autenticação | Login Google, restrição de acesso, rastreio de quem fez o quê | Todos os módulos |
| BI (2ª VA) | KPIs, gráficos, análise temporal | Usa só dados do próprio banco |

**Regras que valem para o sistema inteiro:**

- Toda operação grava data/hora (timestamp) e fica no histórico; registros não podem ser sobrescritos.
- Uma ação num módulo precisa refletir nos outros. Módulo isolado, sem integração, não é aceito.
- O banco precisa modelar os processos (entidades, relacionamentos, restrições), não só guardar o que a tela mostra.
- A 1ª VA precisa deixar volume de dados suficiente para análise temporal na 2ª VA.
- O dashboard da 2ª VA não pode usar dados externos ou simulados.

### Entregáveis e pontuação

| VA | Critério | Pontos |
| --- | --- | --- |
| 1ª | Sistema funcional e UX (navegação, CRUD, fluxo completo sem erros) | 3 |
| 1ª | Módulo financeiro coerente com as operações | 2 |
| 1ª | Banco de dados (modelagem, integridade, persistência) | 1 |
| 1ª | Documentação técnica | 2 |
| 1ª | Exercícios 1 e 2 | 2 |
| 2ª | Dashboard e UX (ligado ao banco, navegação entre visualizações) | 3 |
| 2ª | KPIs coerentes e calculados corretamente | 2 |
| 2ª | Análise dos dados (padrões, problemas, melhorias) | 1 |
| 2ª | Documentação analítica | 2 |
| 2ª | Exercício 3 | 2 |

**Documento da 1ª VA:** descrição do sistema, módulos, modelo de dados (MER), integração entre módulos, regras de negócio e justificativa da arquitetura.

**Formato de entrega da 1ª VA (aviso do professor):** um único ZIP anexado no Classroom com código-fonte completo, `requirements.txt`, scripts SQL/migrations e um README com orientações de execução. Nada de senhas, tokens, credenciais ou chaves no arquivo. Ele vai analisar funcionalidades, regras de negócio, integração entre módulos, estrutura do banco e consistência das operações.

O aviso não cita o documento técnico, que vale 2 pontos no PDF. Coloque-o na pasta `docs/` do ZIP e confirme com o professor se ele também quer o documento separado.

**Documento da 2ª VA:** descrição de cada indicador, análise dos resultados e recomendações baseadas nos dados.

Os exercícios 1, 2 e 3 não estão descritos no PDF, então ficam fora deste cronograma.

## Decisões iniciais e pontos de atenção

**Domínio: corretora de veículos seminovos (SysAuto).** A corretora compra veículos de particulares ou na troca, prepara (mecânica, estética, documentação) e revende à vista ou financiado. Como veículo é item único, o estoque tem dois tipos: o **veículo**, controlado por unidade (placa/chassi) e status, e os **acessórios e peças**, controlados por quantidade com estoque mínimo e custo médio. Consignação e comissão ficam fora do escopo.

| Módulo | Na corretora (regras) |
| --- | --- |
| Cadastro | Clientes (quem compra); fornecedores por tipo: vendedor particular (sempre PF), oficina, estética, despachante, financeira, acessórios; vendedores; marcas/modelos; veículos (nascem `cadastrado`); acessórios. Sem movimentação exclui, com movimentação inativa (RN-01 a 03, 15, 16, 22) |
| Compras | Compra de veículo: `rascunho → aprovada \| recusada \| cancelada`. À vista sai de uma conta financeira; parcelada gera N contas a pagar ao vendedor. Débitos (gravame, IPVA, multa) descontados viram conta a pagar ao credor, ou ficam só informativos. Compra de acessórios com custo médio (RN-04 a 08, 16) |
| Estoque | Veículo: `cadastrado → em_preparacao → disponivel → reservado → vendido`, com histórico de status. Acessórios: saldo pelas movimentações, nunca negativo, alerta de estoque mínimo (RN-15, 16) |
| Operacional | Serviços de preparação por veículo (mecânica, funilaria, estética, elétrica, documentação): `a_fazer → em_andamento → concluido \| cancelado`. Concluir com prestador gera conta a pagar. Peças do estoque somam ao custo. O veículo só fica `disponivel` sem serviço em aberto (RN-09 a 14) |
| Vendas | Orçamento com validade reserva o veículo e aceita sinal → aprovada. Pagamento misto: dinheiro, PIX, transferência, cartão, financiamento (com receita de retorno), parcelado próprio e troca. Cancelamento por estornos. **Sem comissão** (RN-17 a 24) |
| Financeiro | Contas financeiras (caixa/banco) com saldo pelas movimentações; contas a pagar e a receber com status derivado (aberta, vencida, quitada) e baixa parcial; despesas gerais por categoria; estorno em vez de edição (RN-25 a 28) |

Regras de negócio que rendem pontos:
- só vende veículo `disponivel`, ou `reservado` pelo próprio orçamento (RN-18);
- custo total = aquisição + serviços concluídos + peças usadas, calculado numa view, nunca gravado (RN-14);
- a troca é forma de pagamento: o usado entra em `em_preparacao` com custo = valor de troca, e o que passar do total vira devolução ao cliente (RN-21);
- cancelar venda nunca apaga nada: gera estornos, e é bloqueado se o carro da troca já foi vendido (RN-24);
- venda abaixo do custo total exige perfil admin. **Ainda não está nas RN:** adicionar como RN-34 ao implementar Vendas.

### Arquitetura (a real, igual ao CLAUDE.md)

```
sysauto/
├── app.py                  # login + st.navigation por módulo
├── core/                   # conexão (pool), auth, config/secrets, migrate
├── repositories/           # SQL, uma área por entidade/agregado
├── services/               # regras de negócio, validações e transações
├── pages/                  # só interface Streamlit (pages/_ui.py: componente Crud)
├── db/migrations/          # 001_cadastros.sql, 002_compras_estoque.sql... (incrementais)
├── scripts/                # carga_historica.py (2ª VA)
├── tests/services/         # regras puras
├── tests/integracao/       # Postgres temporário (pgserver) + telas (AppTest)
├── docs/                   # enunciado, regras-negocio, setup, MER, documentação das VAs
└── CLAUDE.md               # contexto fixo para os agentes
```

Princípios que valem nota em "Banco de dados" e "Financeiro":

- **Estoque como livro-razão:** uma tabela de movimentações (entrada/saída, origem, documento). O saldo vem dela, nunca de um campo editado à mão.
- **Financeiro gerado pelos services:** compra, preparação e venda criam títulos automaticamente. Nenhuma tela cria título de compra ou venda "na mão".
- **Saldo de conta financeira derivado:** é a soma das movimentações, nunca um campo (RN-25).
- **Estorno em vez de DELETE:** cancelar gera movimento contrário, e o histórico fica intacto.
- **Uma transação por operação de negócio:** se a baixa de estoque falhar, a venda inteira volta.
- **Rastreio:** toda linha guarda `created_at` e o e-mail do usuário logado.
- **Data da operação ≠ auditoria:** toda transação tem `data_operacao` (data de negócio, usada pelo BI), separada de `created_at` (RN-32).
- **Exclusão decidida pelo banco:** toda FK é `ON DELETE RESTRICT`; o service tenta o DELETE e, se a FK recusar, inativa (RN-03).

### Pontos de atenção

1. **A 1ª VA está apertada.** O dia 1 foi entregue; restam 07 e 08/12. Dá para entregar um fluxo completo cortando o que não pontua (lista de corte no cronograma). Se a apresentação for na manhã de 08/12, antecipe a documentação para a noite de 07/12.
2. **Conexão Supabase: resolvido.** Session pooler, porta 5432, usuário `postgres.<project-ref>`, `sslmode=require`. Já configurado, com as migrations 001 e 002 aplicadas.
3. **Login Google: resolvido localmente.** OAuth Client criado e `[auth]` preenchido; o primeiro admin já entrou. Para a URL pública, confira a URI `https://<app>.streamlit.app/oauth2callback` no OAuth Client e o `redirect_uri` nos Secrets do Cloud (`docs/setup.md`, passos 2 e 5).
4. **Dados para a 2ª VA.** Carga histórica pelos próprios services, com `data_operacao` retroativa (RN-33). Mesmo assim, **pergunte ao professor** se essa carga é aceita, e comece a usar o sistema de verdade logo após a 1ª VA.
5. **Você apresenta o código.** Revise o que o agente gerou e peça explicações do que não entender. Use o Gemini como segundo revisor dos diffs grandes.
6. **Segredos fora do Git.** `.streamlit/secrets.toml` sempre no `.gitignore`; no Streamlit Cloud os segredos vão no painel do app.
7. **Deploy no Streamlit Cloud** (diagnóstico completo em `docs/setup.md`, passo 5.3). O botão Deploy só habilita quando todos os campos são válidos:
   - acesso ao repositório privado concedido (Settings → Linked accounts → GitHub);
   - App URL única (ex.: `sysauto-ufape`);
   - main file `app.py`;
   - Secrets em TOML válido;
   - Python 3.12 em Advanced settings.
8. **Trocar a senha do banco.** Ela passou pelo chat. Troque antes de colar os Secrets no Cloud.
9. **RLS no Supabase: resolvido.** A migration 002 ligou o RLS em todas as tabelas, e a API pública do Supabase não lê nem grava nada. **Toda tabela nova precisa ligar o RLS na própria migration** (`tests/integracao/test_rls.py` falha se esquecer).
10. **Liberar o professor em dois lugares:** usuário de teste no OAuth Client e cadastro em Administração → Usuários (`docs/setup.md`, passo 6).

## Cronograma

A 1ª VA foi comprimida em três dias seguidos, de 06/12 até a entrega (08/12), com 3 a 4 horas por dia. A 2ª VA continua com 8 sessões de 2 a 3 horas no sábado ou no domingo, e o Carnaval e o fim de ano ficam como reserva. A coluna Prompt aponta para a seção seguinte.

### 1ª VA — ERP (entrega 08/12)

| Dia | Data | Meta | Pronto quando | Prompt |
| --- | --- | --- | --- | --- |
| Dia 1 ✅ | dom 06/12 | Contexto, regras de negócio, esqueleto, conexão, cadastros | **Feito:** `CLAUDE.md`, `docs/regras-negocio.md`, `docs/setup.md`, migration 001 no Supabase, 6 CRUDs, 78 testes, repositório no GitHub | 0, 1, 2 |
| Dia 2 (\~4h) | seg 07/12 (hoje) | 1) ✅ OAuth + tela de usuários + perfis + RLS (deploy: seguir `docs/setup.md`, passo 5); 2) ✅ Compras → Estoque → Contas a pagar (migrations 003 e 004 no Supabase); 3) ✅ Preparação; 4) ✅ Vendas (migration 005, 208 testes) | Na URL pública, a compra aprovada põe o veículo `em_preparacao` e gera conta a pagar; o serviço concluído soma custo e gera conta a pagar; a venda aprovada baixa o estoque e gera contas a receber | 3, 4, 5 |
| Dia 3 (\~3h) | ter 08/12 (antes da entrega) | ✅ Financeiro (migration 006, adiantado para 07/12, 239 testes), documentação técnica, README, teste do fluxo na URL, ZIP de entrega | ZIP sem segredos anexado no Classroom e app no ar | 6, 7, 7b |

**Modelagem incremental.** Em vez de um `001_schema.sql` único, cada módulo traz sua migration (`002_...`, `003_...`) e atualiza `docs/mer.md`. A 001 já aplicada nunca é editada.

**Trabalhe em paralelo.** Enquanto o agente roda um prompt, faça o que é manual: criar o OAuth Client, configurar o app no Streamlit Cloud, revisar o diff anterior.

**Se faltar tempo, corte nesta ordem:**
1. recibo de venda;
2. cartão e parcelado próprio (fica dinheiro/PIX/transferência e financiamento);
3. débitos informativos da compra;
4. sinal no orçamento;
5. orçamento/reserva (venda direta);
6. troca;
7. despesas gerais no Financeiro;
8. testes além do ponta a ponta.

**Não corte:** login, deploy, compra → estoque → financeiro, preparação → custo do veículo, venda → estoque → financeiro, baixas e a documentação. Só Financeiro e documentação já valem 4 dos 8 pontos do projeto.

### 2ª VA — BI (entrega 23/02)

| Sessão | Fim de semana | Meta | Pronto quando | Prompt |
| --- | --- | --- | --- | --- |
| S4 | 12–13/12 | Ajustes do feedback da 1ª VA; carga histórica | Pelo menos 6 meses de dados no banco | 8 |
| S5 | 19–20/12 | Escolher 8 a 10 KPIs e criar as views SQL | Dois KPIs conferidos à mão batem com as views | 9 |
| Reserva | 26–27/12 e 02–03/01 | Recesso de fim de ano | — | — |
| S6 | 09–10/01 | Página de dashboard: filtros e cards de KPI | Cards mudam com o filtro de período | 10 |
| S7 | 16–17/01 | Gráficos temporais e comparativos | Todos os gráficos leem das views | 10 |
| S8 | 23–24/01 | Seção de alertas para decisão, polimento de UX | Veículos parados e títulos vencidos aparecem destacados | 10 |
| S9 | 30–31/01 | Ler os números: padrões, problemas, recomendações (rascunho) | Rascunho do documento analítico com números reais | 11 |
| Reserva | 06–07/02 | Carnaval | — | — |
| S10 | 13–14/02 | Documento analítico final | Indicadores, análise e recomendações completos | 11 |
| S11 | 20–21/02 | Revisão final na URL pública e ensaio | Tudo pronto antes de 23/02 | — |

Em toda sessão, abra com o prompt de **retomada** e feche com o de **encerramento** (próxima seção). O commit no fim de cada sessão também mostra a evolução do projeto ao professor.

## Prompts para o Claude Code

Cole um prompt por vez e revise o resultado antes do próximo. Nos prompts que pedem plano, aprove ou corrija o plano antes de o agente escrever código. Troque o que estiver entre colchetes.

### Retomada (início de toda sessão)

```
Leia o CLAUDE.md, o docs/regras-negocio.md e o git log dos últimos commits. Me diga em 5 linhas onde paramos, o que está quebrado ou pendente e qual a meta de hoje segundo o cronograma do docs/plano.md: [meta da sessão].
```

### Encerramento (fim de toda sessão)

```
Rode os testes. Atualize a seção "Status" do CLAUDE.md com o que foi feito hoje e o que falta. Faça um commit com mensagem descritiva em português e push.
```

### 0 — Contexto do projeto ✅ feito (06/12)

Gerou o `CLAUDE.md` e a lista de dúvidas de negócio, respondidas com base no sistema gesttotal em `docs/regras-negocio.md`.

### 1 — Modelagem do banco ✅ substituído (06/12)

O modelo saiu das regras de negócio (`docs/regras-negocio.md`) e da `db/migrations/001_cadastros.sql`, já aplicada no Supabase. As tabelas de cada módulo entram nas próximas migrations, cada uma atualizando `docs/mer.md` (MER em Mermaid). Algumas decisões das RN substituem o que o prompt original pedia:
- status do veículo com `cadastrado`;
- 4 perfis (admin, vendedor, financeiro, preparacao);
- sem comissão;
- troca como forma de pagamento.

### 2 — Esqueleto, conexão e cadastros ✅ feito (06/12)

O que foi entregue:
- `app.py` com navegação por módulo;
- `core/db.py` com pool no Session pooler (5432);
- `core/migrate.py`;
- CRUD com busca, exclusão ou inativação e reativação de clientes, fornecedores, vendedores, marcas/modelos, veículos e acessórios;
- validações em `services/validacoes.py`;
- testes de validação, de integração e das telas.

### 3 — Usuários, perfis e deploy ✅ feito (07/12)

O que foi entregue:
- **Tela Administração → Usuários** (só admin): cadastrar, editar, inativar e reativar. O admin não inativa nem altera o próprio perfil ou e-mail, e o sistema nunca fica sem admin ativo (RN-29).
- **Menu por perfil:** montado pela matriz de `services/permissoes.py` (RN-30); o estoque fica só para consulta para vendedor, financeiro e preparação.
- **Migration `002_rls.sql`:** aplicada no Supabase.
- **Testes:** 110 no total.
- **`docs/setup.md` revisado:** diagnóstico do botão Deploy e liberação de usuários.

### 4 — Compras, Estoque e Contas a pagar ✅ feito (07/12)

O que foi entregue:
- migrations 003 e 004;
- `services/compras.py`, `services/estoque.py` e `services/financeiro.py`;
- telas de Compras, Contas financeiras e Contas a pagar;
- estoque com custo, saldo e custo médio derivados;
- MER em `docs/mer.md`;
- 154 testes.

O que fica de base para os próximos prompts:
- **Funções internas para reaproveitar** (recebem `conn`, rodam na transação de quem chama):
  - `estoque._entrada`, `estoque._saida_acessorio` (a saída usa o custo médio), `estoque._estornar_documento`;
  - `financeiro._lancar`, `financeiro._gerar_contas_pagar` (parcelas e vencimentos), `financeiro._estornar_titulos`;
  - `veiculos._criar` e `repositories.veiculos.mudar_status`, que já grava o histórico.
- **O que cada módulo novo amplia, sempre em migration nova:**
  - o CHECK de `origem` de `movimentacoes_estoque`, `movimentacoes_financeiras` e `contas_pagar`;
  - a view `vw_estoque_veiculos` (custo acumulado).
- **Pendências deixadas para o Financeiro:**
  - baixa de títulos: `vw_contas_pagar.valor_pago` hoje é sempre 0;
  - o teste de "cancelar compra com título pago é bloqueado";
  - aporte ou saldo inicial de conta: sem isso, o Caixa fica negativo depois da primeira compra à vista.
- **Lição:** a 003 foi aplicada no Supabase antes do ajuste final, e a correção virou a 004. Migration só vai para o Supabase depois que a suíte passar, e nunca é editada depois de aplicada.

Prompt original:


```
Implemente o módulo de Compras integrado, seguindo as RN-04 a 08, RN-15, RN-16 e RN-25/26 do docs/regras-negocio.md. Entre em modo de plano antes de codar e me mostre as tabelas novas.
- Migration nova (próximo número livre) com: compras de veículo e seus pagamentos e débitos, compras de acessórios e itens, movimentacoes_estoque (livro-razão de veículos e acessórios: tipo, quantidade, custo, origem, id do documento), contas_financeiras, movimentacoes_financeiras e contas_pagar (o mínimo que a compra precisa; baixas ficam para o Financeiro). Toda transação com data_operacao, created_at e usuario_email. Atualize docs/mer.md (erDiagram).
- Compra de veículo de um fornecedor vendedor_particular: o veículo vem de uma ficha 'cadastrado' ou é criado no próprio formulário. Status rascunho → aprovada | recusada | cancelada.
- Aprovar, numa única transação: veículo para em_preparacao com custo de aquisição, histórico de status, movimentação de entrada, saída da conta financeira (à vista) ou N contas a pagar ao vendedor (parcelada), e débitos descontados como contas a pagar ao credor. A soma dos pagamentos fecha com o valor líquido.
- Compra de acessórios com vários itens: ao receber, entradas no livro-razão, custo médio atualizado e conta a pagar (ou saída de caixa). O saldo de acessório nunca fica negativo (garanta no banco ou com lock no service).
- Cancelar compra aprovada gera estornos (saída de estoque, estorno dos títulos em aberto). Bloqueie se já houver título pago ou se o veículo saiu de em_preparacao.
- Tela de Estoque: veículos por status com dias em estoque e custo acumulado; acessórios com saldo, histórico de movimentações e alerta de estoque mínimo.
Escreva testes de integração para services/compras.py, incluindo aprovação, cancelamento e saldo negativo bloqueado.
```

### 5 — Preparação e Vendas ✅ feito (07/12)

O que foi entregue:
- migration 005;
- `services/preparacao.py`, `services/vendas.py` e `services/recibo.py`;
- telas de Preparação, Vendas e Contas a receber;
- custo total do veículo (aquisição + serviços + peças) na `vw_estoque_veiculos`;
- RN-34 (venda abaixo do custo só admin);
- 208 testes.

Decisões que o prompt 6 e a carga histórica precisam saber:
- **Reserva vencida** é liberada sem agendador: ao abrir as telas de Vendas e Veículos e no início das operações de venda. Orçamento retroativo já vencido reserva e libera na mesma transação, o que serve para a carga histórica gerar orçamentos perdidos (taxa de conversão no BI).
- **Data da venda para o BI** é `vendas.data_venda`, gravada na aprovação. `data_operacao` é a data do orçamento.
- **Cancelar venda não estorna o caixa:** o que o cliente já pagou (sinal e à vista) vira conta a pagar de devolução (RN-24).
- **Pendências para o Financeiro:**
  - baixa de contas a pagar e a receber (`valor_pago` e `valor_recebido` hoje são sempre 0 nas views);
  - aporte e saldo inicial de conta;
  - despesas gerais.

Prompt original:


```
Implemente o Operacional (preparação) e Vendas, seguindo as RN-09 a 14 e RN-17 a 24 do docs/regras-negocio.md. Entre em modo de plano antes de codar; nova migration e docs/mer.md atualizado.
Preparação:
- Serviço por veículo em_preparacao: categoria (mecanica, funilaria, estetica, eletrica, documentacao), descrição, valor, prestador opcional (sem prestador = equipe própria). Status a_fazer → em_andamento → concluido, ou cancelado antes de concluir.
- Concluir com prestador e valor > 0 gera conta a pagar ao prestador, na mesma transação.
- Uso de peça do estoque no veículo: saída no livro-razão a custo médio, somada ao custo do veículo.
- Liberar para venda (em_preparacao → disponivel) só sem serviço a_fazer/em_andamento.
- View de custo total do veículo = aquisição + serviços concluídos + peças usadas.
Vendas:
- Orçamento com validade em dias que reserva os veículos; vencido libera e não pode ser aprovado; aceita sinal. Só entra veículo disponivel ou reservado pelo próprio orçamento. A venda referencia o vendedor (cadastro vendedores). Sem comissão.
- Pagamento misto que fecha com o total: dinheiro/PIX/transferência (entra na conta financeira), cartão (a receber da operadora), financiamento (a receber da financeira + receita de retorno = percentual × valor financiado), parcelado próprio (N contas a receber) e troca (RN-21: usado entra em_preparacao com custo = valor de troca; excedente vira conta a pagar de devolução).
- Aprovar, numa transação: veículos vendidos, baixa de acessórios, entrada dos usados da troca, contas a receber, lançamentos de caixa, receita de retorno.
- Venda abaixo do custo total exige perfil admin: registre como RN-34 no docs/regras-negocio.md.
- Cancelar venda aprovada gera estornos (RN-24); bloqueie se o veículo da troca já foi vendido.
- Recibo da venda para download.
Mesmas regras do CLAUDE.md (transação única, estorno, usuario_email, data_operacao). Reaproveite as funções internas de estoque, financeiro e veiculos criadas no prompt 4, e amplie os CHECKs de origem e a vw_estoque_veiculos numa migration nova (nunca edite a 003/004). Contas a receber nasce aqui, espelhando contas_pagar. Escreva os testes dos services.
```

### 6 — Financeiro ✅ feito (07/12)

O que foi entregue:
- migration 006 (`baixas`, `operacoes_caixa`, `despesas`, views de títulos com valor pago derivado, `vw_despesas`);
- baixas e estornos em `services/financeiro.py`, `services/despesas.py`, `services/fluxo_caixa.py`;
- telas: Contas financeiras (aporte, transferência, extrato), Contas a pagar/receber (baixa e estorno, filtro de vencimento), Despesas, Fluxo de caixa (realizado/previsto, dia/mês, gráfico);
- `tests/integracao/test_ponta_a_ponta.py` (compra → preparação → venda com troca e financiamento → baixas, saldos conferidos à mão) e `tests/services/test_arquitetura.py` (títulos só pelos services, páginas sem banco).

O que a documentação (7) e a carga histórica (8) precisam saber:
- **Atraso de pagamento para o BI:** `vw_contas_pagar.ultima_baixa` × `vencimento` (o mesmo em `vw_contas_receber`).
- **Resultado líquido no BI:** receita = vendas aprovadas (`data_venda`) + `retorno_financiamento`; custo = custo total dos veículos vendidos (`vw_estoque_veiculos`); despesas = `despesas` por `data_operacao` (competência).
- **Baixas aceitam data retroativa** (`data=` em `baixar_conta_pagar/receber`, nunca antes da `data_operacao` do título). Aporte e transferência também.

Prompt original:


```
Implemente o Financeiro, que consolida o que os outros módulos geram (RN-25 a 28):
- Contas financeiras e saldo já existem (prompt 4). Falta: aporte/saldo inicial e transferência entre contas, lançados como movimentação.
- Contas a pagar e a receber com filtros (status, vencimento, origem) e status derivado (aberta, vencida, quitada). Baixa total ou parcial, com data_operacao e conta financeira; cada baixa gera uma movimentação. Sem juros e multa.
- Títulos vencidos destacados.
- Fluxo de caixa realizado (movimentações) e previsto (títulos em aberto), por dia e por mês, com saldo acumulado.
- Despesas gerais com categoria (aluguel, salários, impostos, marketing, energia/água/internet, outras).
- Correção só por estorno que referencia o lançamento original.
- Substitua o valor_pago = 0 da vw_contas_pagar e o valor_recebido = 0 da vw_contas_receber pela soma das baixas (CREATE OR REPLACE numa migration nova). Teste que cancelar compra ou venda com título baixado é bloqueado (os services já verificam).
- As telas de Contas a pagar e a receber já existem (só consulta): acrescente a baixa nelas.
Confirme que nenhum título de compra, preparação ou venda é criado fora dos services. Escreva um teste de ponta a ponta: compra de veículo + preparação com serviço e peça + venda com troca e financiamento + baixas, conferindo estoque, custo do veículo, contas a pagar/receber e saldos.
```

### 7 — Documentação da 1ª VA ✅ feito (07/12)

Entregue em `docs/documentacao_1VA.md`, com os seis tópicos do enunciado e uma seção extra sobre os dados para a 2ª VA. Os diagramas (módulos, MER, sequência do fluxo e fluxo de dados) estão em Mermaid, e a consolidação financeira usa os valores do teste de ponta a ponta.

Ficaram três marcas [CONFERIR] para resolver antes da entrega:
- **URL do app publicado:** depende do deploy;
- **carga histórica (RN-33):** aparece duas vezes e depende do prompt 8.

Os diagramas passaram por uma checagem estática de sintaxe, mas não foram renderizados aqui. Confira no GitHub depois do push.

O texto passou depois por uma revisão de estilo (skill humanizer), que mexeu só na prosa. Código, diagramas, números e as marcas [CONFERIR] ficaram iguais.

Prompt original:


```
Leia o código, as migrations, docs/regras-negocio.md e docs/mer.md e escreva docs/documentacao_1VA.md seguindo os tópicos do enunciado: 1) descrição do sistema (contexto, objetivo, escopo); 2) módulos e relação entre eles; 3) modelo de dados (MER + entidades principais); 4) integração entre módulos, com diagrama de sequência do fluxo compra -> preparação -> venda -> financeiro; 5) regras de negócio (RN-xx) e justificativas; 6) arquitetura e por que foi escolhida.
Use só o que existe no código. Marque com [CONFERIR] o que não tiver certeza.
O fluxo do item 4 está exercitado de ponta a ponta em tests/integracao/test_ponta_a_ponta.py (use os valores dele como exemplo numérico), e as regras de camada estão em tests/services/test_arquitetura.py: cite os dois como evidência da integração e da arquitetura.
```

### 7b — Pacote de entrega ✅ feito (07/12)

O que foi entregue e conferido:
- **README.md** na raiz, e `requirements.txt` e `requirements-dev.txt` com versões fixas (o `pandas` agora explícito).
- **App publicado** em https://sysauto-odolvmx3bp9lckqmysehuc.streamlit.app/
- **Varredura de segredos** nos arquivos versionados e nos commits: nenhuma credencial. O único valor de senha encontrado numa URL é o placeholder `[YOUR-PASSWORD]` do Supabase.
- **Ambiente virtual limpo**, montado a partir do `git archive`: dependências instaladas, 239 testes passando, e o app subindo na tela "Configuração pendente" (sem segredos).
- **ZIP** `sysauto-1VA.zip` gerado com `git archive` na raiz. Fica fora do git (`*.zip` no `.gitignore`), sem `secrets.toml`, `.env` nem `.git`.
- **Pendências:**
  - liberar o professor (usuário de teste no OAuth e cadastro na tela Usuários);
  - gerar o ZIP de novo se algo mudar antes do envio.

Prompt original:


```
Prepare o pacote de entrega da 1ª VA. O professor pediu um único ZIP com: código-fonte completo, requirements.txt, scripts SQL/migrations e README com orientações básicas de execução. Nenhuma senha, token, credencial ou chave pode ir no arquivo.
1. Escreva o README.md: o que é o sistema; URL do app publicado; módulos; pré-requisitos (Python 3.12, projeto no Supabase, OAuth Client do Google); como criar o banco (python -m core.migrate); como preencher .streamlit/secrets.toml a partir do secrets.toml.example; como o primeiro admin entra ([app] admin_emails) e cadastra os demais na tela de Usuários; como rodar (streamlit run app.py) e rodar os testes; estrutura de pastas. Aponte para docs/setup.md e docs/regras-negocio.md.
2. Confira que a documentação técnica e o MER estão em docs/.
3. Procure segredos em todos os arquivos versionados e no histórico do git (connection strings, client_secret, cookie_secret, chaves do Supabase, .env). Se achar algum, pare e me avise: credencial que já foi para o GitHub precisa ser trocada.
4. Confirme que o requirements.txt tem todas as dependências com versão e que o app sobe num ambiente virtual limpo.
5. Gere o ZIP só com os arquivos versionados: git archive --format=zip -o sysauto-1VA.zip HEAD. Liste o conteúdo e confirme que .streamlit/secrets.toml, .env e a pasta .git não estão nele.
```

Antes de enviar, libere o professor em dois lugares:
1. **Usuário de teste do OAuth Client**, no Google Cloud Console.
2. **Tela de Usuários do app**, com o e-mail Google dele.

Sem isso o login dele é recusado.

### 8 — Carga histórica (S4)

```
Preciso de volume para análise temporal (RN-33). Crie scripts/carga_historica.py que gera 6 meses de operação chamando os services do sistema, nunca INSERT direto, com data_operacao retroativa (created_at continua sendo o momento real, regra 5 do CLAUDE.md): compras de veículos, preparações e vendas com sazonalidade (mais vendas no início do mês e em dezembro), veículos que ficam parados por meses, alguns cancelamentos, títulos pagos com atraso e alguns em aberto. Marque tudo com um lote_id para eu poder limpar. Todos os services já aceitam data retroativa (data_operacao no rascunho da compra, no orçamento e na despesa; data= em aprovar venda, concluir serviço, cancelar, baixar, aporte e transferência). Orçamento retroativo já vencido é aceito: use para gerar orçamentos perdidos. Antes, me mostre como fica o lote_id.
```

### 9 — KPIs (S5)

```
Atue como analista de BI. Com base no schema e no negócio, proponha 8 a 10 KPIs que respondam perguntas do dono de uma corretora (ex.: faturamento e lucro bruto mensal, margem média por veículo sobre o custo total, tempo médio em estoque, veículos parados há mais de 60 dias, custo médio de preparação, vendas por marca, faixa de preço e vendedor, ticket médio, financiado x à vista, receita de retorno de financiamento, valores a receber de financeiras, inadimplência). Para cada um: pergunta de negócio, fórmula, tabelas usadas, granularidade e visualização sugerida. Todos por data_operacao. Não codifique.
Depois que eu escolher, crie a migration de views (próximo número livre, ex.: 00X_views_bi.sql) com uma view por KPI e um teste que confira dois KPIs contra cálculo manual.
```

### 10 — Dashboard (S6 a S8)

```
Crie a página BI integrada à navegação:
- Filtros: período, marca, faixa de preço, vendedor.
- Cards com os KPIs principais e variação contra o período anterior.
- Gráficos (Plotly ou Altair): faturamento e lucro bruto mensal, margem por marca, tempo em estoque por veículo, fluxo de caixa realizado x previsto, ranking de vendedores.
- Seção "Atenção" com alertas acionáveis: veículos parados há mais de 60 dias, orçamentos vencendo, títulos vencidos há mais de 30 dias, acessórios abaixo do estoque mínimo.
- Consultas só nas views, em repositories/bi.py, chamadas por services/bi.py com st.cache_data e TTL curto. A página só desenha.
Hoje faça apenas: [filtros e cards | gráficos | alertas e polimento].
```

### 11 — Análise e documentação da 2ª VA (S9 e S10)

```
Rode as consultas dos KPIs no banco e me traga os números atuais em tabelas. Depois escreva docs/documentacao_2VA.md com: 1) cada indicador (definição, o que mede, relação com o negócio); 2) análise dos resultados (padrões, tendências, problemas, sempre com números); 3) recomendações de ação justificadas pelos dados. Não invente números: use só o que veio das consultas.
```
