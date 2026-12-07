-- 003: Compras integradas a Estoque e Financeiro.
-- Regras: RN-04..08, RN-15, RN-16, RN-25, RN-26 (docs/regras-negocio.md)
-- Princípios:
--   * custo, saldo e custo médio NUNCA são gravados: vêm do livro-razão por views;
--   * livros-razão (movimentações) e históricos são imutáveis: trigger bloqueia UPDATE/DELETE,
--     correção só por estorno (estorno_de);
--   * saldo de acessório nunca negativo e veículo com saldo 0 ou 1, garantidos por trigger;
--   * views com security_invoker, para não contornar o RLS (API pública do Supabase).

-- ---------------------------------------------------------------- funções utilitárias
CREATE FUNCTION impedir_alteracao() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'Registro imutável em %: corrija por estorno.', TG_TABLE_NAME
        USING ERRCODE = 'restrict_violation';
END $$;

-- veiculo_status_historico (001) também passa a ser imutável
CREATE TRIGGER veiculo_status_historico_imutavel BEFORE UPDATE ON veiculo_status_historico
    FOR EACH ROW EXECUTE FUNCTION impedir_alteracao();

-- ---------------------------------------------------------------- contas financeiras (cadastro)
CREATE TABLE contas_financeiras (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nome          text NOT NULL CHECK (length(trim(nome)) > 0),
    tipo          text NOT NULL CHECK (tipo IN ('caixa', 'banco')),
    banco         text,
    agencia       text,
    conta         text,
    ativo         boolean NOT NULL DEFAULT true,
    created_at    timestamptz NOT NULL DEFAULT now(),
    usuario_email text NOT NULL,
    updated_at    timestamptz,
    updated_por   text
);
CREATE UNIQUE INDEX contas_financeiras_nome_uk ON contas_financeiras (lower(nome));

-- ---------------------------------------------------------------- compras (veículo ou acessórios)
CREATE TABLE compras (
    id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tipo           text NOT NULL CHECK (tipo IN ('veiculo', 'acessorios')),
    fornecedor_id  bigint NOT NULL REFERENCES fornecedores (id) ON DELETE RESTRICT,
    veiculo_id     bigint REFERENCES veiculos (id) ON DELETE RESTRICT,
    valor_veiculo  numeric(12, 2),
    status         text NOT NULL DEFAULT 'rascunho'
                   CHECK (status IN ('rascunho', 'aprovada', 'recusada', 'cancelada')),
    data_operacao  date NOT NULL,
    observacoes    text,
    created_at     timestamptz NOT NULL DEFAULT now(),
    usuario_email  text NOT NULL,
    updated_at     timestamptz,
    updated_por    text,
    CONSTRAINT compras_tipo_ck CHECK (
        (tipo = 'veiculo' AND veiculo_id IS NOT NULL AND valor_veiculo > 0)
        OR (tipo = 'acessorios' AND veiculo_id IS NULL AND valor_veiculo IS NULL))
);
-- um veículo não pode estar em duas compras vivas (RN-08)
CREATE UNIQUE INDEX compras_veiculo_vivo_uk ON compras (veiculo_id) WHERE status IN ('rascunho', 'aprovada');

CREATE TABLE compra_status_historico (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    compra_id       bigint NOT NULL REFERENCES compras (id) ON DELETE RESTRICT,
    status_anterior text,
    status_novo     text NOT NULL,
    motivo          text,
    data_operacao   date NOT NULL,
    created_at      timestamptz NOT NULL DEFAULT now(),
    usuario_email   text NOT NULL
);
CREATE TRIGGER compra_status_historico_imutavel BEFORE UPDATE OR DELETE ON compra_status_historico
    FOR EACH ROW EXECUTE FUNCTION impedir_alteracao();

CREATE TABLE compra_itens (
    id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    compra_id      bigint NOT NULL REFERENCES compras (id) ON DELETE RESTRICT,
    acessorio_id   bigint NOT NULL REFERENCES acessorios (id) ON DELETE RESTRICT,
    quantidade     integer NOT NULL CHECK (quantidade > 0),
    custo_unitario numeric(12, 2) NOT NULL CHECK (custo_unitario > 0),
    created_at     timestamptz NOT NULL DEFAULT now(),
    usuario_email  text NOT NULL,
    CONSTRAINT compra_itens_acessorio_uk UNIQUE (compra_id, acessorio_id)
);

CREATE TABLE compra_pagamentos (
    id                  bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    compra_id           bigint NOT NULL REFERENCES compras (id) ON DELETE RESTRICT,
    forma               text NOT NULL CHECK (forma IN ('dinheiro', 'pix', 'transferencia', 'parcelado')),
    valor               numeric(12, 2) NOT NULL CHECK (valor > 0),
    conta_financeira_id bigint REFERENCES contas_financeiras (id) ON DELETE RESTRICT,
    parcelas            smallint,
    primeiro_vencimento date,
    created_at          timestamptz NOT NULL DEFAULT now(),
    usuario_email       text NOT NULL,
    CONSTRAINT compra_pagamentos_forma_ck CHECK (
        (forma = 'parcelado' AND parcelas BETWEEN 1 AND 60 AND primeiro_vencimento IS NOT NULL
             AND conta_financeira_id IS NULL)
        OR (forma <> 'parcelado' AND conta_financeira_id IS NOT NULL AND parcelas IS NULL
             AND primeiro_vencimento IS NULL))
);

CREATE TABLE compra_debitos (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    compra_id     bigint NOT NULL REFERENCES compras (id) ON DELETE RESTRICT,
    tipo          text NOT NULL CHECK (tipo IN ('gravame', 'ipva', 'multa', 'licenciamento', 'outro')),
    descricao     text,
    credor        text NOT NULL CHECK (length(trim(credor)) > 0),
    valor         numeric(12, 2) NOT NULL CHECK (valor > 0),
    descontado    boolean NOT NULL,
    vencimento    date,
    created_at    timestamptz NOT NULL DEFAULT now(),
    usuario_email text NOT NULL
);

-- ---------------------------------------------------------------- livro-razão de estoque
CREATE TABLE movimentacoes_estoque (
    id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tipo           text NOT NULL CHECK (tipo IN ('entrada', 'saida')),
    veiculo_id     bigint REFERENCES veiculos (id) ON DELETE RESTRICT,
    acessorio_id   bigint REFERENCES acessorios (id) ON DELETE RESTRICT,
    quantidade     integer NOT NULL CHECK (quantidade > 0),
    custo_unitario numeric(12, 2) NOT NULL CHECK (custo_unitario >= 0),
    custo_total    numeric(14, 2) GENERATED ALWAYS AS (quantidade * custo_unitario) STORED,
    origem         text NOT NULL CHECK (origem IN ('compra_veiculo', 'compra_acessorio')),
    documento_id   bigint NOT NULL,
    descricao      text NOT NULL,
    estorno_de     bigint UNIQUE REFERENCES movimentacoes_estoque (id) ON DELETE RESTRICT,
    data_operacao  date NOT NULL,
    created_at     timestamptz NOT NULL DEFAULT now(),
    usuario_email  text NOT NULL,
    CONSTRAINT movimentacoes_estoque_item_ck CHECK (num_nonnulls(veiculo_id, acessorio_id) = 1),
    CONSTRAINT movimentacoes_estoque_veiculo_unidade_ck CHECK (veiculo_id IS NULL OR quantidade = 1)
);
CREATE INDEX movimentacoes_estoque_veiculo_ix ON movimentacoes_estoque (veiculo_id);
CREATE INDEX movimentacoes_estoque_acessorio_ix ON movimentacoes_estoque (acessorio_id);
CREATE INDEX movimentacoes_estoque_documento_ix ON movimentacoes_estoque (origem, documento_id);

-- Saldo: acessório nunca negativo; veículo sempre 0 ou 1. A trava da linha do item
-- serializa movimentações concorrentes do mesmo item.
CREATE FUNCTION checar_saldo_estoque() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    sinal integer := CASE WHEN NEW.tipo = 'entrada' THEN 1 ELSE -1 END;
    saldo integer;
    nome  text;
BEGIN
    IF NEW.acessorio_id IS NOT NULL THEN
        SELECT codigo || ' - ' || acessorios.nome INTO nome FROM acessorios WHERE id = NEW.acessorio_id FOR UPDATE;
        SELECT coalesce(sum(CASE WHEN tipo = 'entrada' THEN quantidade ELSE -quantidade END), 0)
          INTO saldo FROM movimentacoes_estoque WHERE acessorio_id = NEW.acessorio_id;
        IF saldo + sinal * NEW.quantidade < 0 THEN
            RAISE EXCEPTION 'Saldo insuficiente de % (saldo %, movimento %).', nome, saldo, NEW.quantidade
                USING ERRCODE = 'check_violation', CONSTRAINT = 'estoque_saldo_nao_negativo';
        END IF;
    ELSE
        SELECT placa INTO nome FROM veiculos WHERE id = NEW.veiculo_id FOR UPDATE;
        SELECT coalesce(sum(CASE WHEN tipo = 'entrada' THEN 1 ELSE -1 END), 0)
          INTO saldo FROM movimentacoes_estoque WHERE veiculo_id = NEW.veiculo_id;
        IF saldo + sinal NOT IN (0, 1) THEN
            RAISE EXCEPTION 'Movimento inválido para o veículo %: % com saldo %.', nome, NEW.tipo, saldo
                USING ERRCODE = 'check_violation', CONSTRAINT = 'estoque_saldo_nao_negativo';
        END IF;
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER movimentacoes_estoque_saldo BEFORE INSERT ON movimentacoes_estoque
    FOR EACH ROW EXECUTE FUNCTION checar_saldo_estoque();
CREATE TRIGGER movimentacoes_estoque_imutavel BEFORE UPDATE OR DELETE ON movimentacoes_estoque
    FOR EACH ROW EXECUTE FUNCTION impedir_alteracao();

-- ---------------------------------------------------------------- financeiro
CREATE TABLE movimentacoes_financeiras (
    id                  bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    conta_financeira_id bigint NOT NULL REFERENCES contas_financeiras (id) ON DELETE RESTRICT,
    tipo                text NOT NULL CHECK (tipo IN ('entrada', 'saida')),
    valor               numeric(12, 2) NOT NULL CHECK (valor > 0),
    origem              text NOT NULL CHECK (origem IN ('compra')),
    documento_id        bigint NOT NULL,
    descricao           text NOT NULL,
    estorno_de          bigint UNIQUE REFERENCES movimentacoes_financeiras (id) ON DELETE RESTRICT,
    data_operacao       date NOT NULL,
    created_at          timestamptz NOT NULL DEFAULT now(),
    usuario_email       text NOT NULL
);
CREATE INDEX movimentacoes_financeiras_conta_ix ON movimentacoes_financeiras (conta_financeira_id);
CREATE INDEX movimentacoes_financeiras_documento_ix ON movimentacoes_financeiras (origem, documento_id);
CREATE TRIGGER movimentacoes_financeiras_imutavel BEFORE UPDATE OR DELETE ON movimentacoes_financeiras
    FOR EACH ROW EXECUTE FUNCTION impedir_alteracao();

CREATE TABLE contas_pagar (
    id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    fornecedor_id  bigint REFERENCES fornecedores (id) ON DELETE RESTRICT,
    favorecido     text NOT NULL CHECK (length(trim(favorecido)) > 0),
    descricao      text NOT NULL,
    origem         text NOT NULL CHECK (origem IN ('compra_veiculo', 'debito_veiculo', 'compra_acessorio')),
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
    CONSTRAINT contas_pagar_parcela_ck CHECK (parcela BETWEEN 1 AND total_parcelas),
    CONSTRAINT contas_pagar_estorno_ck CHECK (
        num_nulls(estornada_em, estornada_por, motivo_estorno) IN (0, 3))
);
CREATE INDEX contas_pagar_documento_ix ON contas_pagar (origem, documento_id);

-- ---------------------------------------------------------------- views (security_invoker)
CREATE VIEW vw_saldo_contas_financeiras WITH (security_invoker = true) AS
SELECT c.*,
       coalesce(sum(CASE WHEN m.tipo = 'entrada' THEN m.valor ELSE -m.valor END), 0)::numeric(14, 2) AS saldo
  FROM contas_financeiras c
  LEFT JOIN movimentacoes_financeiras m ON m.conta_financeira_id = c.id
 GROUP BY c.id;

CREATE VIEW vw_saldo_acessorios WITH (security_invoker = true) AS
SELECT a.id AS acessorio_id,
       s.saldo,
       s.valor_estoque,
       CASE WHEN s.saldo > 0 THEN round(s.valor_estoque / s.saldo, 2) END AS custo_medio,
       s.saldo < a.estoque_minimo AS abaixo_minimo
  FROM acessorios a
  CROSS JOIN LATERAL (
      SELECT coalesce(sum(CASE WHEN m.tipo = 'entrada' THEN m.quantidade ELSE -m.quantidade END), 0)::integer AS saldo,
             coalesce(sum(CASE WHEN m.tipo = 'entrada' THEN m.custo_total ELSE -m.custo_total END), 0)::numeric(14, 2)
                 AS valor_estoque
        FROM movimentacoes_estoque m WHERE m.acessorio_id = a.id) s;

-- custo acumulado = aquisição líquida de estornos (RN-14: Preparação soma serviços e peças)
CREATE VIEW vw_estoque_veiculos WITH (security_invoker = true) AS
SELECT v.id AS veiculo_id,
       coalesce(sum(CASE WHEN m.tipo = 'entrada' THEN 1 ELSE -1 END), 0)::integer AS saldo,
       coalesce(sum(CASE WHEN m.tipo = 'entrada' THEN m.custo_total ELSE -m.custo_total END), 0)::numeric(14, 2)
           AS custo_acumulado,
       max(m.data_operacao) FILTER (
           WHERE m.tipo = 'entrada'
             AND NOT EXISTS (SELECT 1 FROM movimentacoes_estoque e WHERE e.estorno_de = m.id)) AS data_entrada
  FROM veiculos v
  LEFT JOIN movimentacoes_estoque m ON m.veiculo_id = v.id
 GROUP BY v.id;

CREATE VIEW vw_contas_pagar WITH (security_invoker = true) AS
SELECT cp.*,
       0::numeric(12, 2) AS valor_pago,  -- baixas entram no módulo Financeiro
       cp.valor AS saldo,
       CASE WHEN cp.estornada_em IS NOT NULL THEN 'estornada'
            WHEN 0 >= cp.valor THEN 'quitada'
            WHEN cp.vencimento < current_date THEN 'vencida'
            ELSE 'aberta' END AS status
  FROM contas_pagar cp;

CREATE VIEW vw_compras WITH (security_invoker = true) AS
SELECT c.*,
       f.nome AS fornecedor,
       v.placa,
       ma.nome || ' ' || mo.nome AS veiculo,
       (SELECT string_agg(a.codigo || ' x' || i.quantidade, ', ' ORDER BY a.codigo)
          FROM compra_itens i JOIN acessorios a ON a.id = i.acessorio_id WHERE i.compra_id = c.id) AS itens,
       coalesce(c.valor_veiculo,
                (SELECT sum(i.quantidade * i.custo_unitario) FROM compra_itens i WHERE i.compra_id = c.id),
                0)::numeric(14, 2) AS valor_bruto,
       coalesce((SELECT sum(d.valor) FROM compra_debitos d WHERE d.compra_id = c.id AND d.descontado), 0)
           ::numeric(14, 2) AS descontos,
       coalesce((SELECT sum(p.valor) FROM compra_pagamentos p WHERE p.compra_id = c.id), 0)
           ::numeric(14, 2) AS total_pagamentos
  FROM compras c
  JOIN fornecedores f ON f.id = c.fornecedor_id
  LEFT JOIN veiculos v ON v.id = c.veiculo_id
  LEFT JOIN modelos mo ON mo.id = v.modelo_id
  LEFT JOIN marcas ma ON ma.id = mo.marca_id;

-- ---------------------------------------------------------------- RLS (fecha a API pública do Supabase)
ALTER TABLE contas_financeiras        ENABLE ROW LEVEL SECURITY;
ALTER TABLE compras                   ENABLE ROW LEVEL SECURITY;
ALTER TABLE compra_status_historico   ENABLE ROW LEVEL SECURITY;
ALTER TABLE compra_itens              ENABLE ROW LEVEL SECURITY;
ALTER TABLE compra_pagamentos         ENABLE ROW LEVEL SECURITY;
ALTER TABLE compra_debitos            ENABLE ROW LEVEL SECURITY;
ALTER TABLE movimentacoes_estoque     ENABLE ROW LEVEL SECURITY;
ALTER TABLE movimentacoes_financeiras ENABLE ROW LEVEL SECURITY;
ALTER TABLE contas_pagar              ENABLE ROW LEVEL SECURITY;
