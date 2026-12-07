-- 004: ajuste de inventário no livro-razão de estoque (perda, avaria, sobra de acessórios).
-- O ajuste não tem documento de origem: documento_id passa a ser opcional só para ele.
-- Preparação e Vendas ampliam o CHECK de origem nas próprias migrations.
ALTER TABLE movimentacoes_estoque DROP CONSTRAINT movimentacoes_estoque_origem_check;
ALTER TABLE movimentacoes_estoque ADD CONSTRAINT movimentacoes_estoque_origem_check
    CHECK (origem IN ('compra_veiculo', 'compra_acessorio', 'ajuste'));

ALTER TABLE movimentacoes_estoque ALTER COLUMN documento_id DROP NOT NULL;
ALTER TABLE movimentacoes_estoque ADD CONSTRAINT movimentacoes_estoque_documento_ck
    CHECK (origem = 'ajuste' OR documento_id IS NOT NULL);
-- ajuste é só para acessórios: veículo entra e sai por compra, venda ou troca
ALTER TABLE movimentacoes_estoque ADD CONSTRAINT movimentacoes_estoque_ajuste_ck
    CHECK (origem <> 'ajuste' OR acessorio_id IS NOT NULL);
