# SysAuto: documentação técnica (1ª VA)

**Disciplina:** Sistemas de Informação e suas Tecnologias (UFAPE, BCC, 2026.2), Prof. Assuero Ximenes.
**Sistema:** SysAuto, ERP simplificado de uma corretora de veículos seminovos.
**App publicado:** https://sysauto-odolvmx3bp9lckqmysehuc.streamlit.app/

Este documento descreve o sistema como ele está no código. Os detalhes completos ficam em três documentos de apoio, citados ao longo do texto:
- [`docs/regras-negocio.md`](regras-negocio.md): cada regra de negócio por extenso;
- [`docs/mer.md`](mer.md): o modelo de dados com todos os atributos;
- [`docs/setup.md`](setup.md): instalação e publicação.

## Sumário

1. [Descrição do sistema](#1-descrição-do-sistema)
2. [Módulos](#2-módulos)
3. [Modelo de dados](#3-modelo-de-dados)
4. [Integração entre módulos](#4-integração-entre-módulos)
5. [Regras de negócio](#5-regras-de-negócio)
6. [Arquitetura](#6-arquitetura)
7. [Dados para a 2ª VA](#7-dados-para-a-2ª-va)

## 1. Descrição do sistema

### 1.1 Contexto

A empresa é uma corretora de veículos seminovos. O negócio gira num ciclo:

1. Compra: a loja adquire carros de particulares, à vista ou parcelado. Débitos do carro (IPVA, multa, gravame) podem ser descontados do vendedor.
2. Preparação: o carro passa por mecânica, funilaria, estética, elétrica e documentação, feitas por oficinas e despachantes terceiros ou pela equipe própria. Peças do estoque são aplicadas no carro.
3. Venda: o carro é vendido junto com acessórios. O cliente pode pagar de várias formas na mesma venda: dinheiro, PIX, cartão, financiamento bancário (a loja ainda recebe um retorno da financeira), parcelado pela própria loja e troca. Na troca, o usado do cliente entra no estoque e recomeça o ciclo.
4. Financeiro: cada uma dessas operações mexe no caixa ou gera contas a pagar e a receber, que depois são baixadas.

O lucro de um carro só é conhecido quando se soma tudo o que foi gasto nele: aquisição, serviços e peças. Por isso o sistema calcula o custo total de cada veículo, e a margem da venda sai dele.

### 1.2 Objetivo

O SysAuto registra esse ciclo num sistema único, em que cada operação produz os efeitos devidos nos outros setores. Tudo fica num histórico datado, que é a base que o dashboard da 2ª VA vai analisar.

### 1.3 Escopo implementado

| Área | O que o sistema faz |
|---|---|
| Cadastros | Clientes, fornecedores (vendedor particular, oficina, estética, despachante, financeira, acessórios), vendedores, marcas e modelos, veículos, acessórios e peças. Busca, edição, exclusão ou inativação e reativação. |
| Acesso | Login com conta Google, usuários autorizados com perfil (admin, vendedor, financeiro, preparação), menu e permissões por perfil. |
| Compras | Compra de veículo ou de acessórios com rascunho, aprovação, recusa e cancelamento por estorno. Pagamento à vista ou parcelado, débitos do veículo descontados ou informativos. |
| Estoque | Veículo como item único (placa e chassi) com status e histórico; acessórios com saldo e custo médio. Livro-razão único de movimentações, ajuste de inventário. |
| Preparação | Serviços por veículo (categoria, prestador ou equipe própria, status), peças aplicadas, liberação para venda, custo total do veículo. |
| Vendas | Orçamento com validade que reserva o veículo, sinal, pagamento misto, troca, aprovação, recusa, cancelamento por estorno e recibo para download. |
| Financeiro | Contas financeiras (caixa e bancos) com aporte, transferência e extrato; contas a pagar e a receber com baixa total ou parcial e estorno; despesas gerais; fluxo de caixa realizado e previsto. |

Ficaram fora do escopo, como evolução possível: consignação, comissão de vendedor, juros e multa por atraso, garantia e pós-venda, avaliação técnica formal antes da compra e conferência de caixa. Isso mantém o sistema em escala reduzida, como o enunciado pede, sem perder o ciclo principal. Juros e multa, por exemplo, exigiriam regras de cálculo que não mudam a integração entre os módulos.

### 1.4 Tecnologias e rastreabilidade

- A stack é a obrigatória: Python 3.12, Streamlit, PostgreSQL no Supabase, login Google com `st.login()` e publicação no Streamlit Community Cloud.
- Um workflow do GitHub Actions (`.github/workflows/manter-banco-ativo.yml`) consulta o banco todo dia, para que o Supabase gratuito não pause o projeto por inatividade.
- Toda operação grava duas informações de auditoria (RN-31): quem fez (`usuario_email`, o e-mail do usuário logado) e quando gravou (`created_at`).
- Toda transação grava também a data de negócio (`data_operacao`, RN-32), separada do momento da gravação. É essa data que o BI usa.

## 2. Módulos

### 2.1 Papel de cada módulo

| Módulo | Papel | Telas (`app.py`) | Tabelas principais | Integra com |
|---|---|---|---|---|
| Cadastro | Entidades que todos os outros módulos usam | Clientes, Fornecedores, Vendedores, Marcas e modelos | `clientes`, `fornecedores`, `vendedores`, `marcas`, `modelos` | Todos |
| Autenticação e controle de acesso | Identifica o usuário, libera as telas do perfil e assina cada operação | Login, Usuários | `usuarios` | Todos (o `usuario_email` vai em toda gravação) |
| Compras | Entrada de veículos e acessórios | Compras | `compras`, `compra_pagamentos`, `compra_debitos`, `compra_itens` | Estoque, Financeiro |
| Estoque | Saldo e custo de cada item, status do veículo | Veículos, Acessórios e peças | `veiculos`, `acessorios`, `movimentacoes_estoque` | Compras, Preparação, Vendas |
| Preparação (operacional) | Serviços e peças que deixam o carro pronto para venda | Preparação | `servicos_preparacao`, `pecas_veiculo` | Estoque, Financeiro |
| Vendas | Orçamento, venda e recebimento | Vendas | `vendas`, `venda_itens`, `venda_pagamentos` | Estoque, Financeiro, Cadastro |
| Financeiro | Consolida e liquida o que os outros geram | Contas financeiras, Contas a pagar, Contas a receber, Despesas, Fluxo de caixa | `contas_financeiras`, `movimentacoes_financeiras`, `contas_pagar`, `contas_receber`, `baixas`, `despesas`, `operacoes_caixa` | Compras, Preparação, Vendas |

### 2.2 Relação entre os módulos

Cada seta é uma operação que, numa única transação, grava no módulo de destino:

```mermaid
flowchart LR
    CAD[Cadastro] --> COM[Compras]
    CAD --> PREP[Preparação]
    CAD --> VEN[Vendas]
    COM -- "entrada do veículo / acessórios" --> EST[Estoque]
    COM -- "saída de caixa, contas a pagar" --> FIN[Financeiro]
    PREP -- "saída de peças" --> EST
    PREP -- "serviço concluído: conta a pagar" --> FIN
    PREP -- "liberação: em_preparacao para disponivel" --> EST
    VEN -- "reserva, venda, entrada do usado da troca" --> EST
    VEN -- "caixa, contas a receber, devolução" --> FIN
    EST -- "custo total do veículo" --> VEN
    AUT[Autenticação] -. "usuario_email e perfil" .-> COM
    AUT -.-> PREP
    AUT -.-> VEN
    AUT -.-> FIN
```

### 2.3 Controle de acesso por perfil (RN-29, RN-30)

- Login e liberação: o login é com conta Google, mas só entra o e-mail cadastrado e ativo em `usuarios`.
  - O primeiro administrador vem da configuração (`[app] admin_emails` no `secrets.toml`). Os demais são cadastrados por ele na tela Usuários.
  - A autorização é relida a cada interação, então inativar um usuário tem efeito imediato.
- Matriz de acesso: fica em `services/permissoes.py`, e o menu só mostra (e só roteia) as telas do perfil. E = edita, C = só consulta, – = não vê.

| Tela | admin | vendedor | financeiro | preparacao |
|---|---|---|---|---|
| Início | E | E | E | E |
| Clientes | E | E | – | – |
| Fornecedores | E | – | E | E |
| Vendedores, Marcas e modelos | E | – | – | – |
| Veículos, Acessórios e peças | E | C | C | C |
| Compras | E | – | E | – |
| Preparação | E | – | – | E |
| Vendas | E | E | – | – |
| Contas financeiras, Contas a pagar e a receber, Despesas, Fluxo de caixa | E | – | E | – |
| Usuários | E | – | – | – |

O service também confere o perfil quando a regra depende dele: a venda abaixo do custo (RN-34) relê o perfil no banco antes de aprovar.

## 3. Modelo de dados

O banco tem 29 tabelas e 9 views, criadas por 6 migrations versionadas em `db/migrations/` (`001_cadastros.sql` a `006_financeiro.sql`). O diagrama abaixo mostra as entidades e os relacionamentos. Os atributos de cada tabela estão em [`docs/mer.md`](mer.md).

### 3.1 MER

```mermaid
erDiagram
    marcas ||--o{ modelos : "tem"
    modelos ||--o{ veiculos : "classifica"
    veiculos ||--o{ veiculo_status_historico : "registra"

    fornecedores ||--o{ compras : "vende para a loja"
    veiculos |o--o{ compras : "é comprado em"
    compras ||--o{ compra_status_historico : "registra"
    compras ||--o{ compra_pagamentos : "é paga por"
    compras ||--o{ compra_debitos : "desconta"
    compras ||--o{ compra_itens : "contém"
    acessorios ||--o{ compra_itens : "é comprado em"

    veiculos |o--o{ movimentacoes_estoque : "movimenta"
    acessorios |o--o{ movimentacoes_estoque : "movimenta"
    movimentacoes_estoque |o--o| movimentacoes_estoque : "estorna"

    veiculos ||--o{ servicos_preparacao : "recebe"
    fornecedores |o--o{ servicos_preparacao : "presta"
    servicos_preparacao ||--o{ servico_status_historico : "registra"
    veiculos ||--o{ pecas_veiculo : "recebe"
    acessorios ||--o{ pecas_veiculo : "é aplicado em"

    clientes ||--o{ vendas : "compra"
    vendedores ||--o{ vendas : "atende"
    vendas ||--o{ venda_status_historico : "registra"
    vendas ||--o{ venda_itens : "contém"
    veiculos |o--o{ venda_itens : "é vendido em"
    acessorios |o--o{ venda_itens : "é vendido em"
    vendas ||--o{ venda_pagamentos : "é paga por"
    veiculos |o--o{ venda_pagamentos : "entra na troca"
    fornecedores |o--o{ venda_pagamentos : "financia"

    contas_financeiras ||--o{ movimentacoes_financeiras : "movimenta"
    movimentacoes_financeiras |o--o| movimentacoes_financeiras : "estorna"
    contas_financeiras |o--o{ compra_pagamentos : "paga à vista"
    contas_financeiras |o--o{ venda_pagamentos : "recebe à vista"
    fornecedores |o--o{ contas_pagar : "recebe"
    clientes |o--o{ contas_receber : "deve"
    fornecedores |o--o{ contas_receber : "deve"
    contas_pagar ||--o{ baixas : "é paga por"
    contas_receber ||--o{ baixas : "é recebida por"
    contas_financeiras ||--o{ baixas : "movimenta"
    baixas |o--o| baixas : "estorna"
    contas_financeiras ||--o{ operacoes_caixa : "recebe"
    fornecedores |o--o{ despesas : "recebe"
```

`usuarios` não aparece no diagrama porque não tem FK. Toda tabela guarda o `usuario_email` de quem gravou, como auditoria.

Também não aparecem as ligações de `movimentacoes_estoque`, `movimentacoes_financeiras`, `contas_pagar` e `contas_receber` com o documento que as gerou. Essa ligação é polimórfica (ver 3.3) e por isso não tem FK.

### 3.2 Entidades principais

| Grupo | Tabelas | O que guardam |
|---|---|---|
| Cadastros | `clientes`, `fornecedores`, `vendedores`, `marcas`, `modelos`, `veiculos`, `acessorios`, `contas_financeiras`, `usuarios` | Podem ser editados e inativados (`ativo`); nunca são apagados se já tiverem movimentação. |
| Documentos de operação | `compras`, `servicos_preparacao`, `pecas_veiculo`, `vendas`, `despesas`, `operacoes_caixa` | Registram cada operação: quem fez, quando e por quanto. Os filhos detalham itens, pagamentos e débitos (`compra_*`, `venda_*`). |
| Livros-razão | `movimentacoes_estoque`, `movimentacoes_financeiras`, `baixas` | Cada entrada e saída de estoque, cada entrada e saída de dinheiro, cada pagamento de título. Imutáveis. |
| Títulos | `contas_pagar`, `contas_receber` | Obrigações futuras, com vencimento e parcela. O status é derivado das baixas. |
| Históricos de status | `veiculo_status_historico`, `compra_status_historico`, `servico_status_historico`, `venda_status_historico` | Cada mudança de status, com data de negócio e motivo. Imutáveis. |

### 3.3 Decisões de modelagem

| Decisão | Por quê |
|---|---|
| Livro-razão imutável, correção por estorno. Movimentações, baixas e históricos têm o trigger `impedir_alteracao`, que recusa `UPDATE` e `DELETE`. Corrigir é gravar o lançamento contrário com `estorno_de` apontando o original (único). | O enunciado proíbe sobrescrever registros. Assim o passado fica auditável, e um cancelamento aparece no BI como um evento datado. |
| Saldo, custo e status nunca são gravados. Saem de views sobre os livros-razão: saldo da conta, saldo e custo médio do acessório, custo total do veículo, valor pago e status do título. | Um valor gravado pode divergir das movimentações. Calculado na hora, ele não diverge. |
| Documento de origem polimórfico (`origem` + `documento_id`). | Uma movimentação ou um título pode nascer de compra, venda, serviço, peça, baixa, despesa ou operação de caixa. O par diz qual é o documento. O CHECK de `origem` limita os valores, e os índices em `(origem, documento_id)` deixam as consultas rápidas. |
| `data_operacao` separada de `created_at`. | A data de negócio pode ser retroativa (um lançamento esquecido, ou a carga histórica), mas o momento real da gravação continua registrado. Nenhuma data de negócio fica no futuro. |
| Dinheiro em `numeric(12,2)` e `Decimal`. | Sem erro de arredondamento de ponto flutuante. Parcelas dividem o valor em partes iguais e o centavo que sobra vai para a última. |
| FK `ON DELETE RESTRICT` decidindo entre excluir e inativar (RN-03). | Excluir é tentado num savepoint. Se alguma transação referencia o cadastro, o banco recusa e o sistema inativa. |
| Status do veículo só muda por operação. | O status reflete onde o carro está no ciclo, e cada mudança vai para `veiculo_status_historico`. |
| RLS em todas as tabelas e views com `security_invoker`. | O Supabase expõe uma API pública. Com RLS ligado e sem políticas, essa API não lê nada. O app conecta como dono das tabelas e não é afetado. |

### 3.4 Views

| View | O que calcula |
|---|---|
| `vw_estoque_veiculos` | Custo total do veículo (RN-14) = aquisição (compra ou troca) + serviços concluídos + peças aplicadas, além de saldo (0 ou 1) e data de entrada. A saída da venda não entra na conta, então o custo continua visível depois da venda para calcular a margem. |
| `vw_saldo_acessorios` | Saldo, valor em estoque e custo médio móvel de cada acessório; sinaliza abaixo do mínimo. |
| `vw_saldo_contas_financeiras` | Saldo de cada conta = Σ entradas − Σ saídas. |
| `vw_contas_pagar`, `vw_contas_receber` | Valor pago/recebido = Σ baixas − Σ estornos de baixa; saldo; data da última baixa; status `estornada`, `quitada`, `vencida` ou `aberta`. |
| `vw_compras` | Compra com fornecedor, veículo ou itens, valor bruto, descontos e total dos pagamentos. |
| `vw_vendas` | Venda com cliente, vendedor, itens, total, pagamentos, sinal e situação (inclui `vencido` para orçamento fora da validade). |
| `vw_servicos_preparacao` | Serviço com placa, veículo e prestador. |
| `vw_despesas` | Despesa com valor pago e situação. |

## 4. Integração entre módulos

### 4.1 Como os módulos se conectam

Uma operação que atravessa módulos é sempre conduzida por um service público, o do módulo onde o usuário age:
- ele abre uma única transação de banco (`with erros_do_banco(), transacao() as conn:`);
- dentro dela, chama as funções internas dos outros módulos. Essas funções começam com `_` e recebem a mesma conexão;
- se qualquer parte falha, tudo é desfeito.

Cada módulo oferece aos outros estas funções internas:

| Módulo | Funções internas usadas pelos outros |
|---|---|
| Estoque (`services/estoque.py`) | `_entrada`, `_saida_acessorio`, `_saida_veiculo`, `_estornar_documento` |
| Financeiro (`services/financeiro.py`) | `_lancar`, `_estornar_movimentacoes`, `_gerar_contas_pagar`, `_gerar_contas_receber`, `_estornar_titulos`, `_estornar_titulos_receber`, `_baixar` |
| Veículos (`services/veiculos.py`) | `_criar` (ficha criada dentro da compra ou do orçamento) |
| Preparação (`services/preparacao.py`) | `_tem_preparacao` (bloqueia cancelamentos que deixariam custo sem destino) |

### 4.2 Operações que envolvem mais de um módulo

| Operação (service) | O que acontece na mesma transação |
|---|---|
| Aprovar compra de veículo (`compras.aprovar`) | Entrada no estoque com o custo de aquisição; veículo `cadastrado` → `em_preparacao` (histórico); saída de caixa nas formas à vista; contas a pagar ao vendedor (parcelado) e aos credores dos débitos descontados. |
| Aprovar compra de acessórios | Entrada de cada item no estoque (atualiza o custo médio); caixa ou contas a pagar ao fornecedor. |
| Cancelar compra (`compras.cancelar`) | Estorno da entrada de estoque, do caixa e dos títulos; veículo volta a `cadastrado`. Bloqueado se há título pago, preparação no veículo ou acessório já consumido. |
| Concluir serviço (`preparacao.concluir`) | Serviço `em_andamento` → `concluido` (histórico; passa a compor o custo); com prestador e valor > 0, conta a pagar ao prestador. |
| Usar peça (`preparacao.usar_peca`) | Registro em `pecas_veiculo` e saída do acessório a custo médio, que entra no custo do veículo. Devolver a peça estorna a saída. |
| Liberar para venda (`preparacao.liberar_para_venda`) | `em_preparacao` → `disponivel`, só sem serviço aberto. |
| Salvar orçamento (`vendas.salvar_orcamento`) | Reserva os veículos (`disponivel` → `reservado`); cria a ficha do usado da troca, se for nova. |
| Registrar sinal (`vendas.registrar_sinal`) | Entrada imediata no caixa. |
| Recusar orçamento (`vendas.recusar`) | Libera os veículos; o sinal vira conta a pagar de devolução. |
| Aprovar venda (`vendas.aprovar`) | Veículos → `vendido` e saída do estoque; baixa dos acessórios; entrada no caixa das formas à vista; contas a receber de cartão, financiamento, retorno do financiamento e parcelado; entrada do usado da troca (`em_preparacao`, custo = valor de troca); devolução do excedente da troca. |
| Cancelar venda (`vendas.cancelar`) | Estorna estoque, troca e contas a receber; veículos voltam a `disponivel`; o que já entrou no caixa vira devolução ao cliente. Bloqueado se há parcela recebida ou se o usado da troca já foi vendido, reservado ou preparado. |
| Baixar título (`financeiro.baixar_conta_pagar/receber`) | Registro em `baixas` e movimentação na conta financeira; o status do título muda na view. |
| Lançar despesa já paga (`despesas.criar`) | Despesa, conta a pagar e baixa juntas. |

### 4.3 Fluxo completo: compra → preparação → venda → financeiro

O diagrama segue o teste [`tests/integracao/test_ponta_a_ponta.py`](../tests/integracao/test_ponta_a_ponta.py), com os mesmos valores. O teste executa esse fluxo pelos services, contra um PostgreSQL de verdade, e no fim confere estoque, custo, títulos e saldos. É a evidência automatizada da integração.

```mermaid
sequenceDiagram
    actor U as Usuário
    participant C as Compras
    participant P as Preparação
    participant V as Vendas
    participant E as Estoque
    participant F as Financeiro

    U->>F: Aporte: Banco 100.000 e Caixa 5.000
    U->>C: Aprovar compra do carro por 50.000 (PIX, Banco)
    C->>E: Entrada do carro, custo de aquisição 50.000
    C->>E: Status cadastrado para em_preparacao
    C->>F: Saída de 50.000 no Banco
    U->>C: Aprovar compra de 4 tapetes a 25 (dinheiro, Caixa)
    C->>E: Entrada de 4 tapetes, custo médio 25
    C->>F: Saída de 100 no Caixa
    U->>P: Concluir serviço de funilaria da oficina (1.000)
    P->>F: Conta a pagar de 1.000 à oficina
    U->>P: Usar 1 tapete no carro
    P->>E: Saída de 1 tapete a 25
    Note over E: Custo total do carro = 50.000 + 1.000 + 25 = 51.025
    U->>P: Liberar para venda
    P->>E: Status em_preparacao para disponivel
    U->>V: Orçamento de 60.150 (carro 60.000 + tapete 150)
    V->>E: Status disponivel para reservado
    U->>V: Sinal de 2.000 em dinheiro
    V->>F: Entrada de 2.000 no Caixa
    U->>V: Aprovar venda
    V->>E: Carro vendido, saída do tapete
    V->>E: Usado da troca entra em_preparacao, custo 15.000
    V->>F: Entrada de 3.150 (PIX) no Banco
    V->>F: Contas a receber: financiamento 40.000 e retorno 800
    Note over V: Margem do carro = 60.000 - 51.025 = 8.975
    U->>F: Pagar a oficina (1.000, Banco)
    U->>F: Receber financiamento (40.000) e retorno (800) no Banco
    Note over F: Saldos finais: Caixa 6.900 e Banco 92.950
```

O pagamento da venda fecha com o total: sinal de 2.000 + financiamento de 40.000 + troca de 15.000 + PIX de 3.150 = 60.150. O retorno do financiamento é 2% × 40.000 = 800.

### 4.4 Consolidação financeira do fluxo

Cada número dos saldos finais tem origem numa operação de outro módulo:

| Lançamento | Módulo de origem | Caixa | Banco |
|---|---|---:|---:|
| Aporte (saldo inicial) | Financeiro | +5.000 | +100.000 |
| Compra do carro (PIX) | Compras | | −50.000 |
| Compra dos tapetes (dinheiro) | Compras | −100 | |
| Sinal do orçamento | Vendas | +2.000 | |
| PIX na aprovação da venda | Vendas | | +3.150 |
| Baixa da conta a pagar da oficina | Preparação → Financeiro | | −1.000 |
| Baixa do financiamento | Vendas → Financeiro | | +40.000 |
| Baixa do retorno do financiamento | Vendas → Financeiro | | +800 |
| **Saldo final** | | **6.900** | **92.950** |

No fim do fluxo os três títulos (oficina, financiamento e retorno) estão `quitada`. No estoque ficam 2 tapetes a custo médio de 25 (4 comprados, 1 aplicado no carro e 1 vendido). O usado da troca está em preparação com custo de 15.000, pronto para recomeçar o ciclo. O teste confere cada um desses valores.

### 4.5 Fluxo de dados

```mermaid
flowchart TB
    subgraph OPS [Operações]
        DOC[Documentos: compras, serviços, peças, vendas, despesas, operações de caixa]
    end
    subgraph LIV [Livros-razão imutáveis]
        ME[movimentacoes_estoque]
        MF[movimentacoes_financeiras]
        BX[baixas]
    end
    subgraph TIT [Títulos]
        CP[contas_pagar]
        CR[contas_receber]
    end
    subgraph VWS [Views derivadas]
        VE[vw_estoque_veiculos / vw_saldo_acessorios]
        VS[vw_saldo_contas_financeiras]
        VT[vw_contas_pagar / vw_contas_receber]
    end
    DOC --> ME
    DOC --> MF
    DOC --> CP
    DOC --> CR
    CP --> BX
    CR --> BX
    BX --> MF
    ME --> VE
    MF --> VS
    BX --> VT
    VE --> TELAS[Telas e fluxo de caixa]
    VS --> TELAS
    VT --> TELAS
```

## 5. Regras de negócio

Cada regra tem um código (RN-xx), citado nos testes e no código. O texto completo está em [`docs/regras-negocio.md`](regras-negocio.md). A coluna "Garantida por" indica onde a regra é imposta: no service (validação antes de gravar), no banco (CHECK, trigger, índice único) ou numa view (valor derivado).

### 5.1 Cadastros

| RN | Regra | Justificativa | Garantida por |
|---|---|---|---|
| RN-01 | Cliente PF ou PJ com CPF/CNPJ válido (dígitos verificadores) e único | Identifica quem compra e evita duplicidade de cliente | Service (`validacoes.py`) e `UNIQUE` no documento |
| RN-02 | Fornecedor com tipo: vendedor particular (sempre PF), oficina, estética, despachante, financeira, acessórios | Um cadastro único com papéis diferentes em cada operação | CHECK do tipo; service exige PF no vendedor particular; `UNIQUE` no documento |
| RN-03 | Excluir só o que não tem movimentação; com movimentação, inativar; reativar é possível | Não perder histórico e ainda permitir limpar cadastros errados | FK `RESTRICT` + savepoint (`_base.excluir_ou_inativar`) |

### 5.2 Compras

| RN | Regra | Justificativa | Garantida por |
|---|---|---|---|
| RN-04 | Compra com status rascunho → aprovada, recusada ou cancelada; só a aprovação gera efeitos | Permite montar e revisar a compra antes de mexer em estoque e caixa | Service e histórico |
| RN-05 | Pagamento à vista (sai do caixa) ou parcelado (N contas a pagar); a soma fecha com o valor líquido | Reflete como a loja paga o vendedor particular | Service e CHECK forma × campos |
| RN-05a | Cancelar compra aprovada estorna estoque, caixa e títulos; bloqueado se o carro saiu de preparação, há título pago ou acessório consumido | Desfazer sem apagar, e sem deixar estoque negativo ou dinheiro sem origem | Service e trigger de saldo |
| RN-06 | Débitos (IPVA, multa, gravame) descontados viram conta a pagar ao credor; informativos só ficam registrados | A loja assume a dívida do carro e desconta do vendedor | Service |
| RN-07 | Aprovar: veículo em preparação com custo = valor da compra, entrada de estoque e lançamentos financeiros, numa transação | Compras impacta Estoque e Financeiro de forma atômica | Service (transação única) |
| RN-08 | Placa e chassi únicos entre veículos não vendidos | Um carro vendido pode voltar por recompra ou troca | Índices únicos parciais |

### 5.3 Preparação

| RN | Regra | Justificativa | Garantida por |
|---|---|---|---|
| RN-09 | Serviço com categoria, descrição, valor e prestador opcional, só em veículo em preparação | Serviço só faz sentido no carro que está sendo preparado | Service |
| RN-10 | Status a fazer → em andamento → concluído, ou cancelado (com motivo); concluído fica congelado | Acompanhar o andamento; o valor que entrou no custo não muda depois | Service e histórico imutável |
| RN-11 | Concluir com prestador e valor > 0 gera conta a pagar ao prestador | O serviço terceirizado vira obrigação financeira quando é entregue | Service (transação única) |
| RN-12 | Peça do estoque usada no carro sai a custo médio e soma no custo; devolução estorna | O custo da peça passa do estoque para o carro | Service, `pecas_veiculo` imutável, trigger de saldo |
| RN-13 | Liberar para venda só sem serviço a fazer ou em andamento | Não anunciar carro que ainda está na oficina | Service |
| RN-14 | Custo total = aquisição + serviços concluídos + peças | Base da margem real de cada carro | View `vw_estoque_veiculos` |

### 5.4 Estoque

| RN | Regra | Justificativa | Garantida por |
|---|---|---|---|
| RN-15 | Veículo é item único com status cadastrado → em preparação → disponível → reservado → vendido; status só muda por operação, com histórico; placa, chassi e anos validados | O carro é rastreado individualmente durante todo o ciclo | Service, trigger de saldo (0 ou 1), histórico imutável |
| RN-16 | Acessório com saldo e custo médio derivados; o banco recusa saldo negativo; ajuste de inventário com motivo | Vender ou aplicar só o que existe; custo coerente com as compras | Views e trigger `checar_saldo_estoque` |

### 5.5 Vendas

| RN | Regra | Justificativa | Garantida por |
|---|---|---|---|
| RN-17 | Venda: orçamento → aprovada ou recusada; aprovada só vai para cancelada | Ciclo comercial da loja | Service e histórico |
| RN-18 | Só entra veículo disponível, ou reservado pelo próprio orçamento | Não vender o mesmo carro duas vezes | Service (status do veículo e reserva); índice único impede o mesmo item duas vezes na venda |
| RN-19 | Orçamento com validade (1 a 60 dias) reserva o carro; vencido libera e não aprova; aceita sinal | Segurar o carro para o cliente por tempo limitado | Service; liberação ao abrir as telas e nas operações de venda |
| RN-20 | Pagamento misto (dinheiro, PIX, transferência, cartão, financiamento com retorno, parcelado, troca) que fecha com o total | Reflete como os clientes de seminovos pagam | Service e CHECK forma × campos |
| RN-21 | Troca: usado entra em preparação com custo = valor de troca; excedente vira devolução ao cliente | A troca é forma de pagamento e também uma compra | Service (transação única) |
| RN-22 | Venda referencia o vendedor cadastrado; sem comissão | Saber quem vendeu, separado de quem digitou | FK e service |
| RN-23 | Aprovar: vendido, baixa de acessórios, entrada da troca, contas a receber, caixa e retorno, numa transação | Vendas impacta Estoque e Financeiro de forma atômica | Service (transação única) |
| RN-24 | Cancelar aprovada estorna tudo; o que entrou no caixa vira devolução; bloqueado se o usado já foi vendido, reservado ou preparado | Desfazer a venda sem apagar e sem deixar custo sem destino | Service |
| RN-34 | Venda abaixo do custo total só com perfil admin | Proteger a margem; o vendedor não dá prejuízo sem aval | Service (relê o perfil no banco) e aviso na tela |

### 5.6 Financeiro

| RN | Regra | Justificativa | Garantida por |
|---|---|---|---|
| RN-25 | Saldo da conta = soma das movimentações; aporte/saldo inicial e transferência entram como movimentação | O saldo nunca é digitado, então sempre bate com os lançamentos | View e documento `operacoes_caixa` |
| RN-26 | Status do título derivado (aberta, vencida, quitada); baixa parcial gera movimentação; sem juros e multa; estorno de baixa reabre o título; documento com baixa não cancela | Acompanhar o que falta pagar e receber, sem perder o histórico | View, service, `baixas` imutável |
| RN-27 | Despesa geral com categoria gera contas a pagar; pode nascer paga; cancelar estorna | Permite calcular o resultado líquido no BI | Service |
| RN-28 | Nada é editado ou apagado: correção por estorno; fluxo de caixa realizado e previsto | Rastreabilidade exigida pelo enunciado; visão de caixa para a gestão | Trigger `impedir_alteracao`, `estorno_de` único |

### 5.7 Acesso e dados

| RN | Regra | Justificativa | Garantida por |
|---|---|---|---|
| RN-29 | Login Google; só entra o e-mail autorizado e ativo; primeiro admin pela configuração | Controle de acesso sem gerenciar senhas | `app.py`, `services/usuarios.py` |
| RN-30 | Perfis com páginas visíveis e editáveis | Cada setor vê o que precisa | `services/permissoes.py` |
| RN-31 | Toda gravação tem `created_at` e `usuario_email` | Rastreabilidade das operações | Default no banco e service |
| RN-32 | Toda transação tem `data_operacao`, nunca no futuro | Análise temporal pela data de negócio | Service (`_comum.data_operacao`) |
| RN-33 | Carga histórica pelos próprios services, com data retroativa | Volume para o BI produzido pelas regras do ERP | [CONFERIR: `scripts/carga_historica.py` ainda não existe] |

### 5.8 Consistência garantida pelo banco

O PostgreSQL impõe as regras mais críticas por conta própria, mesmo que a tela ou o service falhem:

- Saldo de estoque: o trigger `checar_saldo_estoque` trava a linha do item e recusa acessório com saldo negativo ou veículo com saldo fora de {0, 1}. Isso cobre entrada dupla do mesmo carro e venda sem entrada.
- Imutabilidade: o trigger `impedir_alteracao` está nos dois livros-razão, em `baixas`, em `pecas_veiculo` e nos quatro históricos de status.
- Unicidade:
  - placa e chassi entre não vendidos;
  - um veículo numa só compra viva (`compras_veiculo_vivo_uk`);
  - o mesmo veículo ou acessório não se repete numa venda;
  - estorno único por lançamento;
  - código de acessório e nome de conta únicos.
- Coerência por CHECK:
  - forma de pagamento × campos obrigatórios;
  - item de estoque e de venda como veículo XOR acessório;
  - baixa de um título só;
  - transferência com contas diferentes;
  - os três campos de estorno sempre juntos;
  - origens válidas.

## 6. Arquitetura

### 6.1 Camadas

```
app.py              ponto de entrada: exige login, monta o menu por perfil (st.navigation)
pages/              interface: formulários, tabelas, gráficos. Só chama services/
services/           regras de negócio, validações e controle da transação
repositories/       SQL explícito, um arquivo por área. Recebem a conexão aberta pelo service
core/               conexão (pool), autenticação, configuração e segredos, migrations
db/migrations/      SQL versionado (001 a 006), nunca editado depois de aplicado
tests/services/     regras puras, sem banco
tests/integracao/   services contra PostgreSQL temporário e telas com streamlit AppTest
docs/               enunciado, regras de negócio, MER, setup e esta documentação
```

A dependência é sempre `pages → services → repositories → core`, nunca no sentido contrário, e nenhuma camada é pulada.

### 6.2 Por que esta arquitetura

O enunciado (seção 5) pede organização clara, separação mínima entre dados, regras e interface, módulos integrados e código que permita evolução. As escolhas atendem a cada ponto:

- Os services não importam Streamlit. Por isso as regras são testadas sem interface e valem do mesmo jeito para quem usa a tela ou para o script de carga histórica.
- Só o service abre a transação, e os repositories recebem a conexão. Assim uma operação que passa por três módulos é atômica.
- O SQL fica todo nos repositories e nas migrations. A tela não sabe que tabela existe.
- O menu e as telas consultam a mesma matriz de acesso (`services/permissoes.py`).
- O PostgreSQL impõe o que não pode quebrar (saldo, imutabilidade, unicidade), então nem um bug na tela consegue gravar dados inconsistentes.
- O Streamlit já entrega interface, navegação e login. O esforço foi para modelagem, regras e integração, que é o foco da disciplina.

### 6.3 Padrões adotados

- Transação:
  - `with erros_do_banco(), transacao() as conn:` em todo service que grava;
  - `erros_do_banco` traduz violações de CHECK e de unicidade em mensagens de negócio;
  - erros para o usuário são `RegraNegocioError`, e a tela só mostra a mensagem.
- Migrations: versionadas e aplicadas por `python -m core.migrate`. Uma migration aplicada nunca é editada; correção vai numa nova (a 004 ajusta a 003, a 005 e a 006 ampliam os CHECKs de origem).
- Segredos: só em `.streamlit/secrets.toml`, que fica fora do Git, ou no painel de Secrets do Streamlit Cloud. Nunca em código ou log.
- Autorização relida a cada execução: perfil e inativação valem na interação seguinte do usuário.
- Cadastro genérico com modo só consulta: o componente `Crud` (`pages/_ui.py`) reúne busca, tabela, diálogos de edição e o modo só consulta para os perfis que não editam.

### 6.4 Evidências

A suíte tem 239 testes: 95 de regras puras e 144 de integração contra um PostgreSQL temporário (pgserver), dos quais 38 abrem as telas com `streamlit.testing.AppTest`. Os testes nunca tocam o banco do Supabase.

| Teste | O que prova |
|---|---|
| [`tests/services/test_arquitetura.py`](../tests/services/test_arquitetura.py) | Varre o código e confere que o SQL de contas a pagar, contas a receber, movimentações financeiras e baixas só existe em `repositories/financeiro.py`; que só `services/financeiro.py` chama as funções que gravam títulos e movimentações (nenhum título de compra, preparação ou venda nasce fora dos services); e que nenhuma página importa `repositories`, `core.db` ou o driver do banco. |
| [`tests/integracao/test_ponta_a_ponta.py`](../tests/integracao/test_ponta_a_ponta.py) | O fluxo da seção 4.3, conferido no final. |
| `tests/integracao/test_rls.py` | Toda tabela tem RLS; um papel sem privilégio não lê nada; as views respeitam o RLS de quem consulta. |
| `tests/integracao/test_compras.py`, `test_preparacao.py`, `test_vendas.py`, `test_financeiro.py` | Cada RN do módulo, inclusive os bloqueios (cancelar com título pago, vender abaixo do custo sem ser admin, peça sem saldo). |
| `tests/integracao/test_telas.py` | Toda tela abre sem erro, e as operações principais (compra, orçamento, aprovação, baixa, aporte, despesa) funcionam pelo formulário. |

## 7. Dados para a 2ª VA

O modelo foi feito para o BI ler direto do ERP, sem dados externos:

- Vendas e receita:
  - `vendas.data_venda` (aprovação) e `venda_itens`;
  - receita de `retorno_financiamento` em `contas_receber`;
  - formas de pagamento em `venda_pagamentos`.
- Margem por veículo: preço do item × custo total de `vw_estoque_veiculos`.
- Giro e tempo parado: `veiculo_status_historico`, que tem a data de cada mudança de status.
- Conversão de orçamentos: `venda_status_historico` e `vw_vendas.situacao` (aprovados, recusados, vencidos).
- Caixa e inadimplência:
  - `movimentacoes_financeiras` por `data_operacao`;
  - `vw_contas_pagar` e `vw_contas_receber` (atraso = `ultima_baixa` − `vencimento`).
- Resultado líquido: receitas − custo dos veículos vendidos − `despesas` por categoria e competência.

Nada é sobrescrito, e cada evento tem data de negócio. Por isso dá para reconstruir o estado de qualquer dia e comparar períodos.

[CONFERIR: o volume para análise temporal virá da carga histórica (RN-33, `scripts/carga_historica.py`, ainda não implementada) e do uso real do sistema após a 1ª VA.]
