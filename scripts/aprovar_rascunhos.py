"""Aprova as compras que ficaram em rascunho de antes de a compra passar a ser registrada
já aprovada (as telas não criam mais rascunhos).

    python -m scripts.aprovar_rascunhos              # lista as compras em rascunho, sem gravar
    python -m scripts.aprovar_rascunhos --confirmar  # aprova cada uma pelos services

Grava no banco configurado (DATABASE_URL no ambiente ou [database] url do secrets.toml).
Cada aprovação é uma transação própria, com as mesmas regras da tela: entrada no estoque,
caixa ou contas a pagar. Os registros ficam em nome de quem gravou o rascunho.
A saída nunca mostra a URL do banco. Em erro inesperado, imprime só o tipo do erro.
"""

from __future__ import annotations

import argparse
import sys

from core.config import database_url
from services import compras
from services.erros import RegraNegocioError


def _descrever(c: dict) -> str:
    item = f"{c['placa']} {c['veiculo']}" if c["tipo"] == "veiculo" else (c["itens"] or "acessórios")
    return f"#{c['id']} de {c['data_operacao']:%d/%m/%Y}: {item}, {c['fornecedor']}"


def main(argv: list[str] | None = None) -> int:
    args = argparse.ArgumentParser(description="Aprova compras antigas em rascunho pelos services.")
    args.add_argument("--confirmar", action="store_true", help="aprova (sem isso, só lista)")
    opcoes = args.parse_args(argv)
    if not database_url():
        print("Banco não configurado: defina DATABASE_URL ou [database] url no secrets.toml.")
        return 1
    try:
        rascunhos = compras.listar(status="rascunho")
        if not rascunhos:
            print("Nenhuma compra em rascunho.")
            return 0
        print(f"Compras em rascunho ({len(rascunhos)}):")
        print("\n".join(f"- {_descrever(c)}" for c in rascunhos))
        if not opcoes.confirmar:
            print("\nNada foi gravado. Para aprovar, rode de novo com --confirmar.")
            return 0
        falhas = 0
        for c in rascunhos:
            try:
                compras.aprovar(c["id"], c["usuario_email"])
                print(f"Aprovada: #{c['id']}")
            except RegraNegocioError as erro:
                falhas += 1
                print(f"Não aprovada: #{c['id']}: {erro}")
    except Exception as erro:  # a mensagem do driver pode conter host e usuário: mostra só o tipo
        print(f"Erro: {type(erro).__name__}")
        return 1
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
