-- 006: Financeiro (RN-25 a 28): aporte/saldo inicial e transferência, baixas de títulos
-- (parciais, com estorno), despesas gerais e valor pago/recebido derivado das baixas.

-- ---------------------------------------------------------------- origens ampliadas
ALTER TABLE movimentacoes_financeiras DROP CONSTRAINT movimentacoes_financeiras_origem_check;
ALTER TABLE movimentacoes_financeiras ADD CONSTRAINT movimentacoes_financeiras_origem_check
    CHECK (origem IN ('compra', 'venda', 'aporte', 'transferencia', 'baixa_pagar', 'baixa_receber'));

ALTER TABLE contas_pagar DROP CONSTRAINT contas_pagar_origem_check;
ALTER TABLE contas_pagar ADD CONSTRAINT contas_pagar_origem_check
    CHECK (origem IN ('compra_veiculo', 'debito_veiculo', 'compra_acessorio', 'servico_preparacao',
                      'devolucao_venda', 'despesa'));

-- ---------------------------------------------------------------- aporte e transferência
-- Documento das movimentações que não nascem de compra/venda. Saldo inicial = aporte.
CREATE TABLE operacoes_caixa (
    id               bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tipo             text NOT NULL CHECK (tipo IN ('aporte', 'transferencia')),
    conta_origem_id  bigint REFERENCES contas_financeiras (id) ON DELETE RESTRICT,
    conta_destino_id bigint NOT NULL REFERENCES contas_financeiras (id) ON DELETE RESTRICT,
    valor            numeric(12, 2) NOT NULL CHECK (valor > 0),
    descricao        text NOT NULL CHECK (length(trim(descricao)) > 0),
    data_operacao    date NOT NULL,
    estornada_em     timestamptz,
    estornada_por    text,
    motivo_estorno   text,
    created_at       timestamptz NOT NULL DEFAULT now(),
    usuario_email    text NOT NULL,
    CONSTRAINT operacoes_caixa_contas_ck CHECK (
        (tipo = 'aporte' AND conta_origem_id IS NULL)
        OR (tipo = 'transferencia' AND conta_origem_id IS NOT NULL AND conta_origem_id <> conta_destino_id)),
    CONSTRAINT operacoes_caixa_estorno_ck CHECK (num_nulls(estornada_em, estornada_por, motivo_estorno) IN (0, 3))
);

-- ---------------------------------------------------------------- baixas (RN-26)
-- Pagamento/recebimento total ou parcial de um título. Imutável: estorno = nova linha.
CREATE TABLE baixas (
    id                  bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    conta_pagar_id      bigint REFERENCES contas_pagar (id) ON DELETE RESTRICT,
    conta_receber_id    bigint REFERENCES contas_receber (id) ON DELETE RESTRICT,
    conta_financeira_id bigint NOT NULL REFERENCES contas_financeiras (id) ON DELETE RESTRICT,
    valor               numeric(12, 2) NOT NULL CHECK (valor > 0),
    data_operacao       date NOT NULL,
    estorno_de          bigint UNIQUE REFERENCES baixas (id) ON DELETE RESTRICT,
    motivo              text,
    created_at          timestamptz NOT NULL DEFAULT now(),
    usuario_email       text NOT NULL,
    CONSTRAINT baixas_titulo_ck CHECK (num_nonnulls(conta_pagar_id, conta_receber_id) = 1),
    CONSTRAINT baixas_estorno_motivo_ck CHECK (estorno_de IS NULL OR motivo IS NOT NULL)
);
CREATE INDEX baixas_pagar_ix ON baixas (conta_pagar_id);
CREATE INDEX baixas_receber_ix ON baixas (conta_receber_id);
CREATE TRIGGER baixas_imutavel BEFORE UPDATE OR DELETE ON baixas
    FOR EACH ROW EXECUTE FUNCTION impedir_alteracao();

-- ---------------------------------------------------------------- despesas gerais (RN-27)
CREATE TABLE despesas (
    id                  bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    categoria           text NOT NULL CHECK (categoria IN ('aluguel', 'salarios', 'impostos', 'marketing',
                                                           'utilidades', 'outras')),
    descricao           text NOT NULL CHECK (length(trim(descricao)) > 0),
    fornecedor_id       bigint REFERENCES fornecedores (id) ON DELETE RESTRICT,
    favorecido          text NOT NULL CHECK (length(trim(favorecido)) > 0),
    valor               numeric(12, 2) NOT NULL CHECK (valor > 0),
    parcelas            smallint NOT NULL DEFAULT 1 CHECK (parcelas BETWEEN 1 AND 60),
    primeiro_vencimento date NOT NULL,
    data_operacao       date NOT NULL,  -- competência
    estornada_em        timestamptz,
    estornada_por       text,
    motivo_estorno      text,
    created_at          timestamptz NOT NULL DEFAULT now(),
    usuario_email       text NOT NULL,
    CONSTRAINT despesas_estorno_ck CHECK (num_nulls(estornada_em, estornada_por, motivo_estorno) IN (0, 3))
);

-- ---------------------------------------------------------------- views (security_invoker)
-- Valor pago/recebido = soma das baixas menos os estornos; status derivado (RN-26).
CREATE OR REPLACE VIEW vw_contas_pagar WITH (security_invoker = true) AS
SELECT cp.*,
       b.pago::numeric(12, 2) AS valor_pago,
       (cp.valor - b.pago)::numeric(12, 2) AS saldo,
       CASE WHEN cp.estornada_em IS NOT NULL THEN 'estornada'
            WHEN b.pago >= cp.valor THEN 'quitada'
            WHEN cp.vencimento < current_date THEN 'vencida'
            ELSE 'aberta' END AS status,
       b.ultima AS ultima_baixa
  FROM contas_pagar cp
  CROSS JOIN LATERAL (
      SELECT coalesce(sum(CASE WHEN x.estorno_de IS NULL THEN x.valor ELSE -x.valor END), 0) AS pago,
             max(x.data_operacao) FILTER (
                 WHERE x.estorno_de IS NULL AND NOT EXISTS (SELECT 1 FROM baixas e WHERE e.estorno_de = x.id)) AS ultima
        FROM baixas x WHERE x.conta_pagar_id = cp.id) b;

CREATE OR REPLACE VIEW vw_contas_receber WITH (security_invoker = true) AS
SELECT cr.*,
       b.recebido::numeric(12, 2) AS valor_recebido,
       (cr.valor - b.recebido)::numeric(12, 2) AS saldo,
       CASE WHEN cr.estornada_em IS NOT NULL THEN 'estornada'
            WHEN b.recebido >= cr.valor THEN 'quitada'
            WHEN cr.vencimento < current_date THEN 'vencida'
            ELSE 'aberta' END AS status,
       b.ultima AS ultima_baixa
  FROM contas_receber cr
  CROSS JOIN LATERAL (
      SELECT coalesce(sum(CASE WHEN x.estorno_de IS NULL THEN x.valor ELSE -x.valor END), 0) AS recebido,
             max(x.data_operacao) FILTER (
                 WHERE x.estorno_de IS NULL AND NOT EXISTS (SELECT 1 FROM baixas e WHERE e.estorno_de = x.id)) AS ultima
        FROM baixas x WHERE x.conta_receber_id = cr.id) b;

CREATE VIEW vw_despesas WITH (security_invoker = true) AS
SELECT d.*,
       f.nome AS fornecedor,
       coalesce(t.pago, 0)::numeric(14, 2) AS valor_pago,
       CASE WHEN d.estornada_em IS NOT NULL THEN 'cancelada'
            WHEN coalesce(t.pago, 0) >= d.valor THEN 'quitada'
            WHEN t.vencidas > 0 THEN 'vencida'
            ELSE 'aberta' END AS situacao
  FROM despesas d
  LEFT JOIN fornecedores f ON f.id = d.fornecedor_id
  LEFT JOIN LATERAL (
      SELECT sum(cp.valor_pago) AS pago, count(*) FILTER (WHERE cp.status = 'vencida') AS vencidas
        FROM vw_contas_pagar cp WHERE cp.origem = 'despesa' AND cp.documento_id = d.id) t ON true;

-- ---------------------------------------------------------------- RLS
ALTER TABLE operacoes_caixa ENABLE ROW LEVEL SECURITY;
ALTER TABLE baixas          ENABLE ROW LEVEL SECURITY;
ALTER TABLE despesas        ENABLE ROW LEVEL SECURITY;
