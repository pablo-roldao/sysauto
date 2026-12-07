# SysAuto: Modelo de dados (MER)

Gerado a partir de `db/migrations/` (001 a 004). As regras de negócio citadas (RN-xx) estão em `docs/regras-negocio.md`.

## Convenções
- **Chave primária:** toda tabela tem `id bigint GENERATED ALWAYS AS IDENTITY`.
- **Auditoria (RN-31):** toda tabela tem `created_at` e `usuario_email`. Os cadastros também têm `updated_at` e `updated_por`.
- **Chaves estrangeiras:** toda FK é `ON DELETE RESTRICT`, e é o banco que decide entre excluir e inativar (RN-03). A única exceção é `veiculo_status_historico → veiculos`, que é `CASCADE`, porque o histórico pertence à ficha.
- **Dinheiro:** `numeric(12,2)`.
- **Datas:** toda transação tem `data_operacao` (data de negócio, usada pelo BI, RN-32), separada de `created_at`.
- **Valores derivados:** saldo, custo e status de título não são gravados. Saem do livro-razão pelas views, que usam `security_invoker`.
- **Imutabilidade:** as movimentações de estoque, as movimentações financeiras e os históricos de status são imutáveis. Um trigger recusa `UPDATE` e `DELETE`, e a correção é feita por estorno (`estorno_de`).
- **RLS:** está ligado em todas as tabelas, sem políticas. Isso fecha a API pública do Supabase. O app conecta como `postgres` e não é afetado.

## Diagrama

```mermaid
erDiagram
    usuarios {
        bigint id PK
        text email UK "minúsculo"
        text nome
        text perfil "admin|vendedor|financeiro|preparacao"
        boolean ativo
    }
    clientes {
        bigint id PK
        char tipo_pessoa "PF|PJ"
        text nome
        varchar documento UK "CPF/CNPJ válido"
        text telefone
        text email
        text cidade
        char uf
        boolean ativo
    }
    fornecedores {
        bigint id PK
        text tipo "vendedor_particular|oficina|estetica|despachante|financeira|acessorios"
        char tipo_pessoa "PF|PJ"
        text nome
        varchar documento UK
        text chave_pix
        boolean ativo
    }
    vendedores {
        bigint id PK
        text nome
        char cpf UK
        boolean ativo
    }
    marcas {
        bigint id PK
        text nome UK "sem diferenciar maiúsculas"
        boolean ativo
    }
    modelos {
        bigint id PK
        bigint marca_id FK
        text nome "único por marca"
        boolean ativo
    }
    veiculos {
        bigint id PK
        bigint modelo_id FK
        varchar placa "única entre não vendidos"
        char chassi "17, único entre não vendidos"
        varchar renavam
        smallint ano_fabricacao ">= 1950"
        smallint ano_modelo "fabricação ou +1"
        int km ">= 0"
        numeric preco_venda "> 0"
        text status "cadastrado|em_preparacao|disponivel|reservado|vendido"
        boolean ativo
    }
    veiculo_status_historico {
        bigint id PK
        bigint veiculo_id FK
        text status_anterior
        text status_novo
        text motivo
        date data_operacao
    }
    acessorios {
        bigint id PK
        text codigo UK "maiúsculo"
        text nome
        numeric preco_venda "> 0"
        int estoque_minimo ">= 0"
        boolean ativo
    }
    contas_financeiras {
        bigint id PK
        text nome UK
        text tipo "caixa|banco"
        text banco
        text agencia
        text conta
        boolean ativo
    }
    compras {
        bigint id PK
        text tipo "veiculo|acessorios"
        bigint fornecedor_id FK
        bigint veiculo_id FK "só tipo veiculo; 1 compra viva por veículo"
        numeric valor_veiculo "só tipo veiculo, > 0"
        text status "rascunho|aprovada|recusada|cancelada"
        date data_operacao
        text observacoes
    }
    compra_status_historico {
        bigint id PK
        bigint compra_id FK
        text status_anterior
        text status_novo
        text motivo
        date data_operacao
    }
    compra_itens {
        bigint id PK
        bigint compra_id FK
        bigint acessorio_id FK "único por compra"
        int quantidade "> 0"
        numeric custo_unitario "> 0"
    }
    compra_pagamentos {
        bigint id PK
        bigint compra_id FK
        text forma "dinheiro|pix|transferencia|parcelado"
        numeric valor "> 0"
        bigint conta_financeira_id FK "à vista"
        smallint parcelas "parcelado, 1 a 60"
        date primeiro_vencimento "parcelado"
    }
    compra_debitos {
        bigint id PK
        bigint compra_id FK
        text tipo "gravame|ipva|multa|licenciamento|outro"
        text credor
        numeric valor "> 0"
        boolean descontado
        date vencimento
    }
    movimentacoes_estoque {
        bigint id PK
        text tipo "entrada|saida"
        bigint veiculo_id FK "um dos dois"
        bigint acessorio_id FK "um dos dois"
        int quantidade "> 0; veículo = 1"
        numeric custo_unitario ">= 0"
        numeric custo_total "gerado"
        text origem "compra_veiculo|compra_acessorio|ajuste"
        bigint documento_id "id do documento de origem"
        bigint estorno_de FK "único"
        date data_operacao
    }
    movimentacoes_financeiras {
        bigint id PK
        bigint conta_financeira_id FK
        text tipo "entrada|saida"
        numeric valor "> 0"
        text origem "compra"
        bigint documento_id
        bigint estorno_de FK "único"
        date data_operacao
    }
    contas_pagar {
        bigint id PK
        bigint fornecedor_id FK "nulo para credor de débito"
        text favorecido
        text descricao
        text origem "compra_veiculo|debito_veiculo|compra_acessorio"
        bigint documento_id
        smallint parcela
        smallint total_parcelas
        numeric valor "> 0"
        date vencimento
        date data_operacao
        timestamptz estornada_em
    }

    marcas ||--o{ modelos : "tem"
    modelos ||--o{ veiculos : "classifica"
    veiculos ||--o{ veiculo_status_historico : "registra"
    fornecedores ||--o{ compras : "vende"
    veiculos ||--o{ compras : "é comprado em"
    compras ||--o{ compra_status_historico : "registra"
    compras ||--o{ compra_itens : "contém"
    acessorios ||--o{ compra_itens : "é comprado em"
    compras ||--o{ compra_pagamentos : "é paga por"
    contas_financeiras ||--o{ compra_pagamentos : "paga à vista"
    compras ||--o{ compra_debitos : "informa"
    veiculos ||--o{ movimentacoes_estoque : "entra/sai"
    acessorios ||--o{ movimentacoes_estoque : "entra/sai"
    movimentacoes_estoque |o--o| movimentacoes_estoque : "estorna"
    contas_financeiras ||--o{ movimentacoes_financeiras : "movimenta"
    movimentacoes_financeiras |o--o| movimentacoes_financeiras : "estorna"
    fornecedores |o--o{ contas_pagar : "recebe"
```

`documento_id` liga uma movimentação ou um título ao documento que o gerou, junto com `origem`. Por exemplo, `origem='compra_veiculo'` e `documento_id = compras.id`. É uma referência polimórfica, então não há FK. Vendas e Preparação vão usar o mesmo par.

## Views (derivados, `security_invoker`)

| View | O que calcula |
|---|---|
| `vw_compras` | Compra com fornecedor, veículo (marca, modelo, placa) ou resumo dos itens. Também `valor_bruto` (valor do veículo ou soma dos itens), `descontos` (débitos descontados) e `total_pagamentos`. Valor líquido = bruto − descontos. |
| `vw_estoque_veiculos` | Por veículo: `saldo` (0 ou 1), `custo_acumulado` = entradas − saídas a custo, ou seja, a aquisição líquida de estornos, e `data_entrada` (última entrada não estornada). Preparação vai somar serviços e peças aqui (RN-14). |
| `vw_saldo_acessorios` | Por acessório: `saldo` = Σ entradas − Σ saídas, `valor_estoque` = Σ custos de entrada − Σ custos de saída, `custo_medio` = valor_estoque ÷ saldo (custo médio móvel) e `abaixo_minimo`. |
| `vw_contas_pagar` | Título com `valor_pago` (0 até existirem baixas), `saldo` e status derivado: `estornada`, `quitada`, `vencida` (vencimento passado com saldo) ou `aberta`. |
| `vw_saldo_contas_financeiras` | Conta com `saldo` = Σ entradas − Σ saídas. |

## Regras garantidas pelo banco
- **Saldo de estoque:** o trigger `checar_saldo_estoque` trava a linha do item e recusa acessório com saldo negativo ou veículo com saldo fora de {0, 1} (entrada dupla, saída sem entrada).
- **Imutabilidade:** o trigger `impedir_alteracao` está nos livros-razão e nos históricos.
- **Unicidade:**
  - placa e chassi são únicos entre os veículos não vendidos (índices parciais);
  - um veículo não fica em duas compras vivas (`compras_veiculo_vivo_uk`);
  - um mesmo acessório não aparece duas vezes na mesma compra.
- **Coerência por CHECK:**
  - tipo de compra × veículo/valor;
  - forma de pagamento × conta/parcelas;
  - item de estoque (veículo XOR acessório);
  - documento obrigatório fora de ajuste;
  - estorno de título com os três campos juntos.
