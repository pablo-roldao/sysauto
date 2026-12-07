"""Recibo da venda em HTML pronto para imprimir (o navegador salva em PDF). Função pura:
recebe os dados de services.vendas.recibo e devolve o documento, sem dependência nova."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from html import escape

FORMAS = {"dinheiro": "Dinheiro", "pix": "PIX", "transferencia": "Transferência", "cartao": "Cartão",
          "financiamento": "Financiamento", "parcelado": "Parcelado próprio", "troca": "Troca"}


def moeda(valor: Decimal | None) -> str:
    texto = f"{Decimal(valor or 0):,.2f}"
    return "R$ " + texto.replace(",", "X").replace(".", ",").replace("X", ".")


def _detalhe_pagamento(p: dict) -> str:
    if p["forma"] == "troca":
        return f"Veículo {p['placa_troca']} ({p['veiculo_troca']})"
    if p["forma"] in ("cartao", "parcelado"):
        return f"{p['parcelas']}x a partir de {p['primeiro_vencimento']:%d/%m/%Y}"
    if p["forma"] == "financiamento":
        return f"{p['financeira']}"
    return "Sinal" if p["sinal"] else (p.get("conta") or "")


def gerar_html(dados: dict, empresa: str = "SysAuto Seminovos") -> str:
    venda, cliente = dados["venda"], dados["cliente"]
    linhas_itens = "".join(
        "<tr><td>{}</td><td class='n'>{}</td><td class='n'>{}</td><td class='n'>{}</td></tr>".format(
            escape(f"{i['placa']} - {i['veiculo']} {i['ano_modelo']}" if i["veiculo_id"]
                   else f"{i['codigo']} - {i['acessorio']}"),
            i["quantidade"], moeda(i["preco_unitario"]), moeda(i["quantidade"] * i["preco_unitario"]))
        for i in dados["itens"])
    linhas_pag = "".join(
        f"<tr><td>{escape(FORMAS[p['forma']])}</td><td>{escape(_detalhe_pagamento(p))}</td>"
        f"<td class='n'>{moeda(p['valor'])}</td></tr>"
        for p in dados["pagamentos"])
    documento = escape(cliente.get("documento") or "")
    return f"""<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8"><title>Recibo da venda #{venda['id']}</title>
<style>
 body {{ font-family: system-ui, sans-serif; max-width: 760px; margin: 2rem auto; color: #1a1a1a; }}
 h1 {{ font-size: 1.4rem; margin-bottom: 0; }} .sub {{ color: #555; margin-top: .25rem; }}
 table {{ width: 100%; border-collapse: collapse; margin: 1rem 0; }}
 th, td {{ border-bottom: 1px solid #ccc; padding: .4rem; text-align: left; }} .n {{ text-align: right; }}
 .total {{ font-weight: 700; }} .assinatura {{ margin-top: 4rem; border-top: 1px solid #333; width: 60%; padding-top: .3rem; }}
</style></head><body>
<h1>{escape(empresa)}: recibo de venda nº {venda['id']}</h1>
<p class="sub">Data da venda: {venda['data_venda']:%d/%m/%Y} · Vendedor: {escape(venda['vendedor'])}</p>
<p><strong>Cliente:</strong> {escape(cliente['nome'])} {('· ' + documento) if documento else ''}</p>
<h2>Itens</h2>
<table><thead><tr><th>Descrição</th><th class="n">Qtd</th><th class="n">Preço</th><th class="n">Total</th></tr></thead>
<tbody>{linhas_itens}</tbody>
<tfoot><tr class="total"><td colspan="3">Total</td><td class="n">{moeda(venda['total'])}</td></tr></tfoot></table>
<h2>Pagamento</h2>
<table><thead><tr><th>Forma</th><th>Detalhe</th><th class="n">Valor</th></tr></thead><tbody>{linhas_pag}</tbody></table>
<p>Recebemos de {escape(cliente['nome'])} o valor de {moeda(venda['total'])} referente aos itens acima.</p>
<p class="assinatura">{escape(empresa)}</p>
<p class="sub">Emitido em {datetime.now():%d/%m/%Y %H:%M}.</p>
</body></html>"""
