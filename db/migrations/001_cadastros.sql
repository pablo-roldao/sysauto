-- 001: cadastros base do SysAuto
-- Regras: RN-01..RN-03, RN-08, RN-15, RN-22, RN-29, RN-31 (docs/regras-negocio.md)
-- Toda FK é ON DELETE RESTRICT: é o banco que diz se um cadastro "tem movimentação" (RN-03).

-- Usuários autorizados (RN-29, RN-30)
CREATE TABLE usuarios (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    email         text NOT NULL UNIQUE CHECK (email = lower(email)),
    nome          text NOT NULL,
    perfil        text NOT NULL CHECK (perfil IN ('admin', 'vendedor', 'financeiro', 'preparacao')),
    ativo         boolean NOT NULL DEFAULT true,
    created_at    timestamptz NOT NULL DEFAULT now(),
    usuario_email text NOT NULL,
    updated_at    timestamptz,
    updated_por   text
);

-- Clientes: quem compra da loja (RN-01)
CREATE TABLE clientes (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tipo_pessoa   char(2) NOT NULL CHECK (tipo_pessoa IN ('PF', 'PJ')),
    nome          text NOT NULL CHECK (length(trim(nome)) > 0),
    documento     varchar(14) NOT NULL UNIQUE,
    telefone      text,
    email         text,
    cidade        text,
    uf            char(2),
    ativo         boolean NOT NULL DEFAULT true,
    created_at    timestamptz NOT NULL DEFAULT now(),
    usuario_email text NOT NULL,
    updated_at    timestamptz,
    updated_por   text,
    CHECK ((tipo_pessoa = 'PF' AND documento ~ '^\d{11}$') OR (tipo_pessoa = 'PJ' AND documento ~ '^\d{14}$'))
);

-- Fornecedores: vendedores particulares, oficinas, estética, despachantes, financeiras, acessórios (RN-02)
CREATE TABLE fornecedores (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tipo          text NOT NULL CHECK (tipo IN ('vendedor_particular', 'oficina', 'estetica',
                                                'despachante', 'financeira', 'acessorios')),
    tipo_pessoa   char(2) NOT NULL CHECK (tipo_pessoa IN ('PF', 'PJ')),
    nome          text NOT NULL CHECK (length(trim(nome)) > 0),
    documento     varchar(14) NOT NULL UNIQUE,
    telefone      text,
    email         text,
    cidade        text,
    uf            char(2),
    chave_pix     text,
    ativo         boolean NOT NULL DEFAULT true,
    created_at    timestamptz NOT NULL DEFAULT now(),
    usuario_email text NOT NULL,
    updated_at    timestamptz,
    updated_por   text,
    CHECK ((tipo_pessoa = 'PF' AND documento ~ '^\d{11}$') OR (tipo_pessoa = 'PJ' AND documento ~ '^\d{14}$'))
);

-- Vendedores da loja (RN-22)
CREATE TABLE vendedores (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nome          text NOT NULL CHECK (length(trim(nome)) > 0),
    cpf           char(11) NOT NULL UNIQUE CHECK (cpf ~ '^\d{11}$'),
    telefone      text,
    email         text,
    ativo         boolean NOT NULL DEFAULT true,
    created_at    timestamptz NOT NULL DEFAULT now(),
    usuario_email text NOT NULL,
    updated_at    timestamptz,
    updated_por   text
);

CREATE TABLE marcas (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nome          text NOT NULL CHECK (length(trim(nome)) > 0),
    ativo         boolean NOT NULL DEFAULT true,
    created_at    timestamptz NOT NULL DEFAULT now(),
    usuario_email text NOT NULL,
    updated_at    timestamptz,
    updated_por   text
);
CREATE UNIQUE INDEX marcas_nome_uk ON marcas (lower(nome));

CREATE TABLE modelos (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    marca_id      bigint NOT NULL REFERENCES marcas (id) ON DELETE RESTRICT,
    nome          text NOT NULL CHECK (length(trim(nome)) > 0),
    ativo         boolean NOT NULL DEFAULT true,
    created_at    timestamptz NOT NULL DEFAULT now(),
    usuario_email text NOT NULL,
    updated_at    timestamptz,
    updated_por   text
);
CREATE UNIQUE INDEX modelos_marca_nome_uk ON modelos (marca_id, lower(nome));

-- Veículos (RN-08, RN-15). Status 'cadastrado' = ficha criada, ainda fora do estoque.
CREATE TABLE veiculos (
    id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    modelo_id      bigint NOT NULL REFERENCES modelos (id) ON DELETE RESTRICT,
    placa          varchar(7) NOT NULL CHECK (placa ~ '^[A-Z]{3}[0-9][A-Z0-9][0-9]{2}$'),
    chassi         char(17) NOT NULL CHECK (chassi ~ '^[A-HJ-NPR-Z0-9]{17}$'),
    renavam        varchar(11),
    ano_fabricacao smallint NOT NULL CHECK (ano_fabricacao >= 1950),
    ano_modelo     smallint NOT NULL CHECK (ano_modelo IN (ano_fabricacao, ano_fabricacao + 1)),
    cor            text,
    combustivel    text CHECK (combustivel IN ('flex', 'gasolina', 'etanol', 'diesel', 'eletrico', 'hibrido')),
    cambio         text CHECK (cambio IN ('manual', 'automatico')),
    km             integer NOT NULL DEFAULT 0 CHECK (km >= 0),
    preco_venda    numeric(12, 2) NOT NULL CHECK (preco_venda > 0),
    status         text NOT NULL DEFAULT 'cadastrado'
                   CHECK (status IN ('cadastrado', 'em_preparacao', 'disponivel', 'reservado', 'vendido')),
    observacoes    text,
    ativo          boolean NOT NULL DEFAULT true,
    created_at     timestamptz NOT NULL DEFAULT now(),
    usuario_email  text NOT NULL,
    updated_at     timestamptz,
    updated_por    text
);
-- Placa e chassi únicos entre veículos não vendidos (RN-08)
CREATE UNIQUE INDEX veiculos_placa_uk  ON veiculos (placa)  WHERE status <> 'vendido';
CREATE UNIQUE INDEX veiculos_chassi_uk ON veiculos (chassi) WHERE status <> 'vendido';

-- Histórico de status do veículo: só INSERT (RN-15).
-- CASCADE porque o histórico pertence ao veículo: a exclusão física só é permitida
-- para veículo ainda 'cadastrado' (regra no service); movimentações reais (compras,
-- vendas) referenciam veiculos com RESTRICT e bloqueiam a exclusão.
CREATE TABLE veiculo_status_historico (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    veiculo_id      bigint NOT NULL REFERENCES veiculos (id) ON DELETE CASCADE,
    status_anterior text,
    status_novo     text NOT NULL,
    motivo          text,
    data_operacao   date NOT NULL DEFAULT current_date,
    created_at      timestamptz NOT NULL DEFAULT now(),
    usuario_email   text NOT NULL
);

-- Acessórios e peças (RN-16). Quantidade virá das movimentações de estoque.
CREATE TABLE acessorios (
    id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    codigo         text NOT NULL CHECK (length(trim(codigo)) > 0),
    nome           text NOT NULL CHECK (length(trim(nome)) > 0),
    descricao      text,
    preco_venda    numeric(12, 2) NOT NULL CHECK (preco_venda > 0),
    estoque_minimo integer NOT NULL DEFAULT 0 CHECK (estoque_minimo >= 0),
    ativo          boolean NOT NULL DEFAULT true,
    created_at     timestamptz NOT NULL DEFAULT now(),
    usuario_email  text NOT NULL,
    updated_at     timestamptz,
    updated_por    text
);
CREATE UNIQUE INDEX acessorios_codigo_uk ON acessorios (upper(codigo));
