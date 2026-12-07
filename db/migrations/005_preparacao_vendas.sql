-- 005: Preparação (RN-09 a 14) e Vendas (RN-17 a 24), com contas a receber.
--   * amplia as origens dos livros-razão e de contas a pagar (sem editar a 003/004);
--   * serviços e peças usadas no veículo somam no custo total (vw_estoque_veiculos);
--   * venda = orçamento com validade que reserva os veículos -> aprovada | recusada -> cancelada;
--   * contas a receber espelham contas a pagar (baixas no módulo Financeiro).

-- ---------------------------------------------------------------- origens ampliadas
ALTER TABLE movimentacoes_estoque DROP CONSTRAINT movimentacoes_estoque_origem_check;
ALTER TABLE movimentacoes_estoque ADD CONSTRAINT movimentacoes_estoque_origem_check
    CHECK (origem IN ('compra_veiculo', 'compra_acessorio', 'ajuste', 'preparacao', 'venda', 'troca'));

ALTER TABLE movimentacoes_financeiras DROP CONSTRAINT movimentacoes_financeiras_origem_check;
ALTER TABLE movimentacoes_financeiras ADD CONSTRAINT movimentacoes_financeiras_origem_check
    CHECK (origem IN ('compra', 'venda'));

ALTER TABLE contas_pagar DROP CONSTRAINT contas_pagar_origem_check;
ALTER TABLE contas_pagar ADD CONSTRAINT contas_pagar_origem_check
    CHECK (origem IN ('compra_veiculo', 'debito_veiculo', 'compra_acessorio', 'servico_preparacao',
                      'devolucao_venda'));

-- ---------------------------------------------------------------- preparação
CREATE TABLE servicos_preparacao (
    id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    veiculo_id     bigint NOT NULL REFERENCES veiculos (id) ON DELETE RESTRICT,
    categoria      text NOT NULL
                   CHECK (categoria IN ('mecanica', 'funilaria', 'estetica', 'eletrica', 'documentacao')),
    descricao      text NOT NULL CHECK (length(trim(descricao)) > 0),
    valor          numeric(12, 2) NOT NULL CHECK (valor >= 0),
    fornecedor_id  bigint REFERENCES fornecedores (id) ON DELETE RESTRICT,  -- nulo = equipe própria
    status         text NOT NULL DEFAULT 'a_fazer'
                   CHECK (status IN ('a_fazer', 'em_andamento', 'concluido', 'cancelado')),
    vencimento     date,  -- da conta a pagar ao prestador, gerada na conclusão
    data_operacao  date NOT NULL,
    created_at     timestamptz NOT NULL DEFAULT now(),
    usuario_email  text NOT NULL,
    updated_at     timestamptz,
    updated_por    text
);
CREATE INDEX servicos_preparacao_veiculo_ix ON servicos_preparacao (veiculo_id);

CREATE TABLE servico_status_historico (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    servico_id      bigint NOT NULL REFERENCES servicos_preparacao (id) ON DELETE RESTRICT,
    status_anterior text,
    status_novo     text NOT NULL,
    motivo          text,
    data_operacao   date NOT NULL,
    created_at      timestamptz NOT NULL DEFAULT now(),
    usuario_email   text NOT NULL
);
CREATE TRIGGER servico_status_historico_imutavel BEFORE UPDATE OR DELETE ON servico_status_historico
    FOR EACH ROW EXECUTE FUNCTION impedir_alteracao();

-- Peça do estoque aplicada no veículo: documento da saída no livro-razão (origem 'preparacao').
-- Imutável; devolver a peça = estorno da movimentação.
CREATE TABLE pecas_veiculo (
    id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    veiculo_id     bigint NOT NULL REFERENCES veiculos (id) ON DELETE RESTRICT,
    acessorio_id   bigint NOT NULL REFERENCES acessorios (id) ON DELETE RESTRICT,
    quantidade     integer NOT NULL CHECK (quantidade > 0),
    data_operacao  date NOT NULL,
    created_at     timestamptz NOT NULL DEFAULT now(),
    usuario_email  text NOT NULL
);
CREATE INDEX pecas_veiculo_veiculo_ix ON pecas_veiculo (veiculo_id);
CREATE TRIGGER pecas_veiculo_imutavel BEFORE UPDATE OR DELETE ON pecas_veiculo
    FOR EACH ROW EXECUTE FUNCTION impedir_alteracao();

-- ---------------------------------------------------------------- vendas
CREATE TABLE vendas (
    id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    cliente_id     bigint NOT NULL REFERENCES clientes (id) ON DELETE RESTRICT,
    vendedor_id    bigint NOT NULL REFERENCES vendedores (id) ON DELETE RESTRICT,
    status         text NOT NULL DEFAULT 'orcamento'
                   CHECK (status IN ('orcamento', 'aprovada', 'recusada', 'cancelada')),
    data_operacao  date NOT NULL,  -- data do orçamento
    validade_dias  smallint NOT NULL CHECK (validade_dias BETWEEN 1 AND 60),
    valido_ate     date GENERATED ALWAYS AS (data_operacao + validade_dias) STORED,
    data_venda     date,           -- data da aprovação (a que o BI usa)
    observacoes    text,
    created_at     timestamptz NOT NULL DEFAULT now(),
    usuario_email  text NOT NULL,
    updated_at     timestamptz,
    updated_por    text,
    CONSTRAINT vendas_data_venda_ck CHECK (data_venda IS NULL OR data_venda >= data_operacao)
);

CREATE TABLE venda_status_historico (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    venda_id        bigint NOT NULL REFERENCES vendas (id) ON DELETE RESTRICT,
    status_anterior text,
    status_novo     text NOT NULL,
    motivo          text,
    data_operacao   date NOT NULL,
    created_at      timestamptz NOT NULL DEFAULT now(),
    usuario_email   text NOT NULL
);
CREATE TRIGGER venda_status_historico_imutavel BEFORE UPDATE OR DELETE ON venda_status_historico
    FOR EACH ROW EXECUTE FUNCTION impedir_alteracao();

CREATE TABLE venda_itens (
    id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    venda_id       bigint NOT NULL REFERENCES vendas (id) ON DELETE RESTRICT,
    veiculo_id     bigint REFERENCES veiculos (id) ON DELETE RESTRICT,
    acessorio_id   bigint REFERENCES acessorios (id) ON DELETE RESTRICT,
    quantidade     integer NOT NULL CHECK (quantidade > 0),
    preco_unitario numeric(12, 2) NOT NULL CHECK (preco_unitario > 0),
    created_at     timestamptz NOT NULL DEFAULT now(),
    usuario_email  text NOT NULL,
    CONSTRAINT venda_itens_item_ck CHECK (num_nonnulls(veiculo_id, acessorio_id) = 1),
    CONSTRAINT venda_itens_veiculo_unidade_ck CHECK (veiculo_id IS NULL OR quantidade = 1)
);
CREATE UNIQUE INDEX venda_itens_veiculo_uk ON venda_itens (venda_id, veiculo_id) WHERE veiculo_id IS NOT NULL;
CREATE UNIQUE INDEX venda_itens_acessorio_uk ON venda_itens (venda_id, acessorio_id) WHERE acessorio_id IS NOT NULL;
CREATE INDEX venda_itens_veiculo_ix ON venda_itens (veiculo_id);

CREATE TABLE venda_pagamentos (
    id                  bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    venda_id            bigint NOT NULL REFERENCES vendas (id) ON DELETE RESTRICT,
    forma               text NOT NULL CHECK (forma IN ('dinheiro', 'pix', 'transferencia', 'cartao',
                                                       'financiamento', 'parcelado', 'troca')),
    valor               numeric(12, 2) NOT NULL CHECK (valor > 0),
    sinal               boolean NOT NULL DEFAULT false,  -- pago no orçamento, já lançado no caixa
    conta_financeira_id bigint REFERENCES contas_financeiras (id) ON DELETE RESTRICT,
    parcelas            smallint,
    primeiro_vencimento date,
    fornecedor_id       bigint REFERENCES fornecedores (id) ON DELETE RESTRICT,  -- financeira
    percentual_retorno  numeric(5, 2),
    veiculo_id          bigint REFERENCES veiculos (id) ON DELETE RESTRICT,      -- veículo da troca
    data_operacao       date,  -- só do sinal
    created_at          timestamptz NOT NULL DEFAULT now(),
    usuario_email       text NOT NULL,
    CONSTRAINT venda_pagamentos_forma_ck CHECK (
        CASE forma
            WHEN 'cartao' THEN parcelas BETWEEN 1 AND 12 AND primeiro_vencimento IS NOT NULL
                               AND num_nonnulls(conta_financeira_id, fornecedor_id, percentual_retorno, veiculo_id) = 0
            WHEN 'parcelado' THEN parcelas BETWEEN 1 AND 60 AND primeiro_vencimento IS NOT NULL
                               AND num_nonnulls(conta_financeira_id, fornecedor_id, percentual_retorno, veiculo_id) = 0
            WHEN 'financiamento' THEN fornecedor_id IS NOT NULL AND percentual_retorno BETWEEN 0 AND 100
                               AND primeiro_vencimento IS NOT NULL
                               AND num_nonnulls(conta_financeira_id, parcelas, veiculo_id) = 0
            WHEN 'troca' THEN veiculo_id IS NOT NULL
                               AND num_nonnulls(conta_financeira_id, parcelas, primeiro_vencimento, fornecedor_id,
                                                percentual_retorno) = 0
            ELSE conta_financeira_id IS NOT NULL
                               AND num_nonnulls(parcelas, primeiro_vencimento, fornecedor_id, percentual_retorno,
                                                veiculo_id) = 0
        END),
    CONSTRAINT venda_pagamentos_sinal_ck CHECK (
        (sinal AND forma IN ('dinheiro', 'pix', 'transferencia') AND data_operacao IS NOT NULL)
        OR (NOT sinal AND data_operacao IS NULL))
);
CREATE INDEX venda_pagamentos_veiculo_ix ON venda_pagamentos (veiculo_id);

-- ---------------------------------------------------------------- contas a receber
CREATE TABLE contas_receber (
    id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    cliente_id     bigint REFERENCES clientes (id) ON DELETE RESTRICT,
    fornecedor_id  bigint REFERENCES fornecedores (id) ON DELETE RESTRICT,  -- financeira
    devedor        text NOT NULL CHECK (length(trim(devedor)) > 0),
    descricao      text NOT NULL,
    origem         text NOT NULL CHECK (origem IN ('venda_cartao', 'venda_financiamento',
                                                   'retorno_financiamento', 'venda_parcelado')),
    documento_id   bigint NOT NULL,
    parcela        smallint NOT NULL DEFAULT 1,
    total_parcelas smallint NOT NULL DEFAULT 1,
    valor          numeric(12, 2) NOT NULL CHECK (valor > 0),
    vencimento     date NOT NULL,
    data_operacao  date NOT NULL,
    estornada_em   timestamptz,
    estornada_por  text,
    motivo_estorno text,
    created_at     timestamptz NOT NULL DEFAULT now(),
    usuario_email  text NOT NULL,
    CONSTRAINT contas_receber_parcela_ck CHECK (parcela BETWEEN 1 AND total_parcelas),
    CONSTRAINT contas_receber_estorno_ck CHECK (num_nulls(estornada_em, estornada_por, motivo_estorno) IN (0, 3))
);
CREATE INDEX contas_receber_documento_ix ON contas_receber (origem, documento_id);

-- ---------------------------------------------------------------- views (security_invoker)
-- Custo total do veículo (RN-14) = aquisição (compra ou troca, líquida de estornos)
-- + serviços concluídos + peças aplicadas (líquidas de devoluções). A saída de venda fica de
-- fora, para o custo continuar visível depois da venda (margem).
CREATE OR REPLACE VIEW vw_estoque_veiculos WITH (security_invoker = true) AS
SELECT v.id AS veiculo_id,
       mov.saldo,
       (mov.aquisicao + srv.custo + pec.custo)::numeric(14, 2) AS custo_acumulado,
       mov.data_entrada,
       mov.aquisicao::numeric(14, 2) AS custo_aquisicao,
       srv.custo::numeric(14, 2) AS custo_servicos,
       pec.custo::numeric(14, 2) AS custo_pecas
  FROM veiculos v
  CROSS JOIN LATERAL (
      SELECT coalesce(sum(CASE WHEN m.tipo = 'entrada' THEN 1 ELSE -1 END), 0)::integer AS saldo,
             coalesce(sum(CASE WHEN m.tipo = 'entrada' THEN m.custo_total ELSE -m.custo_total END)
                          FILTER (WHERE m.origem IN ('compra_veiculo', 'troca')), 0) AS aquisicao,
             max(m.data_operacao) FILTER (
                 WHERE m.tipo = 'entrada' AND m.estorno_de IS NULL
                   AND NOT EXISTS (SELECT 1 FROM movimentacoes_estoque e WHERE e.estorno_de = m.id)) AS data_entrada
        FROM movimentacoes_estoque m WHERE m.veiculo_id = v.id) mov
  CROSS JOIN LATERAL (
      SELECT coalesce(sum(s.valor), 0) AS custo
        FROM servicos_preparacao s WHERE s.veiculo_id = v.id AND s.status = 'concluido') srv
  CROSS JOIN LATERAL (
      SELECT coalesce(sum(CASE WHEN m.tipo = 'saida' THEN m.custo_total ELSE -m.custo_total END), 0) AS custo
        FROM pecas_veiculo p
        JOIN movimentacoes_estoque m ON m.origem = 'preparacao' AND m.documento_id = p.id
       WHERE p.veiculo_id = v.id) pec;

CREATE VIEW vw_contas_receber WITH (security_invoker = true) AS
SELECT cr.*,
       0::numeric(12, 2) AS valor_recebido,  -- baixas entram no módulo Financeiro
       cr.valor AS saldo,
       CASE WHEN cr.estornada_em IS NOT NULL THEN 'estornada'
            WHEN 0 >= cr.valor THEN 'quitada'
            WHEN cr.vencimento < current_date THEN 'vencida'
            ELSE 'aberta' END AS status
  FROM contas_receber cr;

CREATE VIEW vw_servicos_preparacao WITH (security_invoker = true) AS
SELECT s.*, v.placa, ma.nome || ' ' || mo.nome AS veiculo, f.nome AS prestador
  FROM servicos_preparacao s
  JOIN veiculos v ON v.id = s.veiculo_id
  JOIN modelos mo ON mo.id = v.modelo_id
  JOIN marcas ma ON ma.id = mo.marca_id
  LEFT JOIN fornecedores f ON f.id = s.fornecedor_id;

CREATE VIEW vw_vendas WITH (security_invoker = true) AS
SELECT vd.*,
       c.nome AS cliente,
       vn.nome AS vendedor,
       CASE WHEN vd.status = 'orcamento' AND vd.valido_ate < current_date THEN 'vencido'
            ELSE vd.status END AS situacao,
       (SELECT string_agg(ve.placa || ' ' || ma.nome || ' ' || mo.nome, ', ' ORDER BY ve.placa)
          FROM venda_itens i JOIN veiculos ve ON ve.id = i.veiculo_id
          JOIN modelos mo ON mo.id = ve.modelo_id JOIN marcas ma ON ma.id = mo.marca_id
         WHERE i.venda_id = vd.id) AS veiculos,
       (SELECT string_agg(a.codigo || ' x' || i.quantidade, ', ' ORDER BY a.codigo)
          FROM venda_itens i JOIN acessorios a ON a.id = i.acessorio_id WHERE i.venda_id = vd.id) AS acessorios,
       coalesce((SELECT sum(i.quantidade * i.preco_unitario) FROM venda_itens i WHERE i.venda_id = vd.id), 0)
           ::numeric(14, 2) AS total,
       coalesce((SELECT sum(p.valor) FROM venda_pagamentos p WHERE p.venda_id = vd.id), 0)
           ::numeric(14, 2) AS total_pagamentos,
       coalesce((SELECT sum(p.valor) FROM venda_pagamentos p WHERE p.venda_id = vd.id AND p.sinal), 0)
           ::numeric(14, 2) AS sinal
  FROM vendas vd
  JOIN clientes c ON c.id = vd.cliente_id
  JOIN vendedores vn ON vn.id = vd.vendedor_id;

-- ---------------------------------------------------------------- RLS (fecha a API pública do Supabase)
ALTER TABLE servicos_preparacao      ENABLE ROW LEVEL SECURITY;
ALTER TABLE servico_status_historico ENABLE ROW LEVEL SECURITY;
ALTER TABLE pecas_veiculo            ENABLE ROW LEVEL SECURITY;
ALTER TABLE vendas                   ENABLE ROW LEVEL SECURITY;
ALTER TABLE venda_status_historico   ENABLE ROW LEVEL SECURITY;
ALTER TABLE venda_itens              ENABLE ROW LEVEL SECURITY;
ALTER TABLE venda_pagamentos         ENABLE ROW LEVEL SECURITY;
ALTER TABLE contas_receber           ENABLE ROW LEVEL SECURITY;
