"""SQL do painel da tela inicial: contagens de pendências por módulo (só leitura)."""

from __future__ import annotations

import psycopg

PENDENCIAS = """
SELECT
  (SELECT count(*) FROM compras WHERE status = 'rascunho') AS compras_rascunho,
  (SELECT count(*) FROM veiculos v
    WHERE v.ativo AND v.status = 'em_preparacao'
      AND NOT EXISTS (SELECT 1 FROM servicos_preparacao s
                       WHERE s.veiculo_id = v.id AND s.status IN ('a_fazer', 'em_andamento'))) AS prontos_liberar,
  (SELECT count(*) FROM servicos_preparacao WHERE status IN ('a_fazer', 'em_andamento')) AS servicos_abertos,
  (SELECT count(*) FROM veiculos WHERE ativo AND status = 'disponivel') AS disponiveis,
  (SELECT count(*) FROM vw_vendas WHERE situacao = 'orcamento') AS orcamentos_abertos,
  (SELECT count(*) FROM vw_vendas WHERE situacao = 'orcamento' AND valido_ate <= current_date + 3) AS orcamentos_vencendo,
  (SELECT count(*) FROM vw_contas_pagar WHERE status = 'vencida') AS pagar_vencidas,
  (SELECT coalesce(sum(saldo), 0) FROM vw_contas_pagar WHERE status = 'vencida') AS pagar_vencidas_valor,
  (SELECT count(*) FROM vw_contas_pagar WHERE status = 'aberta' AND vencimento <= current_date + 7) AS pagar_semana,
  (SELECT count(*) FROM vw_contas_receber WHERE status = 'vencida') AS receber_vencidas,
  (SELECT coalesce(sum(saldo), 0) FROM vw_contas_receber WHERE status = 'vencida') AS receber_vencidas_valor,
  (SELECT count(*) FROM vw_contas_receber WHERE status = 'aberta' AND vencimento <= current_date + 7) AS receber_semana,
  (SELECT count(*) FROM vw_saldo_acessorios s JOIN acessorios a ON a.id = s.acessorio_id
    WHERE a.ativo AND s.abaixo_minimo) AS acessorios_abaixo_minimo
"""

PRIMEIROS_PASSOS = """
SELECT
  EXISTS (SELECT 1 FROM contas_financeiras WHERE ativo) AS tem_conta,
  EXISTS (SELECT 1 FROM fornecedores WHERE ativo AND tipo = 'vendedor_particular') AS tem_vendedor_particular,
  EXISTS (SELECT 1 FROM compras WHERE status = 'aprovada') AS tem_compra,
  EXISTS (SELECT 1 FROM veiculos WHERE status IN ('disponivel', 'reservado', 'vendido')) AS tem_liberado,
  EXISTS (SELECT 1 FROM clientes WHERE ativo) AND EXISTS (SELECT 1 FROM vendedores WHERE ativo) AS tem_cliente_vendedor,
  EXISTS (SELECT 1 FROM vendas WHERE status = 'aprovada') AS tem_venda
"""


def pendencias(conn: psycopg.Connection) -> dict:
    return conn.execute(PENDENCIAS).fetchone()


def primeiros_passos(conn: psycopg.Connection) -> dict:
    return conn.execute(PRIMEIROS_PASSOS).fetchone()
