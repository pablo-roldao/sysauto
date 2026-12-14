"""Aprova as compras que ficaram em rascunho de antes de a compra passar a ser registrada
já aprovada (as telas não criam mais rascunhos).

    python -m scripts.aprovar_rascunhos              # lista as compras em rascunho, sem gravar
    python -m scripts.aprovar_rascunhos --confirmar  # aprova cada uma pelos services
    python -m scripts.aprovar_rascunhos --recusar 7 --motivo "Rascunho de teste" --confirmar
                                                     # recusa um rascunho que não deve virar compra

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
    args.add_argument("--confirmar", action="store_true", help="grava (sem isso, só lista)")
    args.add_argument("--recusar", type=int, metavar="ID", help="recusa esta compra em vez de aprovar as demais")
    args.add_argument("--motivo", help="motivo da recusa (obrigatório com --recusar)")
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
        if opcoes.recusar is not None:
            alvo = next((c for c in rascunhos if c["id"] == opcoes.recusar), None)
            if alvo is None:
                print(f"\nA compra #{opcoes.recusar} não está em rascunho. Nada foi gravado.")
                return 1
            if not opcoes.confirmar:
                print(f"\nNada foi gravado. Para recusar a #{alvo['id']}, rode de novo com --confirmar.")
                return 0
            try:
                compras.recusar(alvo["id"], opcoes.motivo or "", alvo["usuario_email"])
            except RegraNegocioError as erro:
                print(f"Não recusada: #{alvo['id']}: {erro}")
                return 1
            print(f"Recusada: #{alvo['id']}")
            return 0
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
        if falhas:
            print("\nUm rascunho que não deve virar compra pode ser recusado com --recusar ID --motivo TEXTO.")
    except Exception as erro:  # a mensagem do driver pode conter host e usuário: mostra só o tipo
        print(f"Erro: {type(erro).__name__}")
        return 1
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
