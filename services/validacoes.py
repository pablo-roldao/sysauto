"""Validações e normalizações puras (sem banco). Cada função recebe o valor bruto
digitado, devolve o valor normalizado e lança RegraNegocioError se inválido."""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal, InvalidOperation

from services.erros import RegraNegocioError

ANO_MINIMO = 1950
UFS = {
    "AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO", "MA", "MT", "MS", "MG", "PA",
    "PB", "PR", "PE", "PI", "RJ", "RN", "RS", "RO", "RR", "SC", "SP", "SE", "TO",
}


def so_digitos(valor: str | None) -> str:
    return re.sub(r"\D", "", valor or "")


def texto_obrigatorio(valor: str | None, campo: str) -> str:
    valor = (valor or "").strip()
    if not valor:
        raise RegraNegocioError(f"{campo} é obrigatório.")
    return valor


def texto_opcional(valor: str | None) -> str | None:
    valor = (valor or "").strip()
    return valor or None


def _digito_verificador(numeros: str, pesos: list[int]) -> int:
    resto = sum(int(n) * p for n, p in zip(numeros, pesos)) % 11
    return 0 if resto < 2 else 11 - resto


def cpf_valido(cpf: str) -> bool:
    cpf = so_digitos(cpf)
    if len(cpf) != 11 or cpf == cpf[0] * 11:
        return False
    d1 = _digito_verificador(cpf[:9], list(range(10, 1, -1)))
    d2 = _digito_verificador(cpf[:10], list(range(11, 1, -1)))
    return cpf[-2:] == f"{d1}{d2}"


def cnpj_valido(cnpj: str) -> bool:
    cnpj = so_digitos(cnpj)
    if len(cnpj) != 14 or cnpj == cnpj[0] * 14:
        return False
    pesos1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    pesos2 = [6] + pesos1
    d1 = _digito_verificador(cnpj[:12], pesos1)
    d2 = _digito_verificador(cnpj[:13], pesos2)
    return cnpj[-2:] == f"{d1}{d2}"


def cpf(valor: str | None) -> str:
    numeros = so_digitos(valor)
    if not cpf_valido(numeros):
        raise RegraNegocioError("CPF inválido.")
    return numeros


def cnpj(valor: str | None) -> str:
    numeros = so_digitos(valor)
    if not cnpj_valido(numeros):
        raise RegraNegocioError("CNPJ inválido.")
    return numeros


def documento(tipo_pessoa: str, valor: str | None) -> str:
    """CPF para PF, CNPJ para PJ."""
    if tipo_pessoa == "PF":
        return cpf(valor)
    if tipo_pessoa == "PJ":
        return cnpj(valor)
    raise RegraNegocioError("Tipo de pessoa deve ser PF ou PJ.")


def tipo_pessoa(valor: str | None) -> str:
    valor = (valor or "").strip().upper()
    if valor not in ("PF", "PJ"):
        raise RegraNegocioError("Tipo de pessoa deve ser PF ou PJ.")
    return valor


def uf(valor: str | None) -> str | None:
    valor = (valor or "").strip().upper()
    if not valor:
        return None
    if valor not in UFS:
        raise RegraNegocioError(f"UF inválida: {valor}.")
    return valor


def email(valor: str | None) -> str | None:
    valor = (valor or "").strip().lower()
    if not valor:
        return None
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", valor):
        raise RegraNegocioError("E-mail inválido.")
    return valor


PLACA_ANTIGA = re.compile(r"^[A-Z]{3}[0-9]{4}$")
PLACA_MERCOSUL = re.compile(r"^[A-Z]{3}[0-9][A-Z][0-9]{2}$")


def placa(valor: str | None) -> str:
    """Aceita padrão antigo (ABC1234) ou Mercosul (ABC1D23), com ou sem hífen."""
    normalizada = re.sub(r"[\s-]", "", valor or "").upper()
    if not (PLACA_ANTIGA.match(normalizada) or PLACA_MERCOSUL.match(normalizada)):
        raise RegraNegocioError("Placa inválida: use o padrão antigo (ABC-1234) ou Mercosul (ABC1D23).")
    return normalizada


def chassi(valor: str | None) -> str:
    """VIN: 17 caracteres alfanuméricos, sem as letras I, O e Q."""
    normalizado = re.sub(r"\s", "", valor or "").upper()
    if len(normalizado) != 17:
        raise RegraNegocioError("Chassi deve ter exatamente 17 caracteres.")
    if not re.fullmatch(r"[A-HJ-NPR-Z0-9]{17}", normalizado):
        raise RegraNegocioError("Chassi só aceita letras e números, sem I, O ou Q.")
    return normalizado


def renavam(valor: str | None) -> str | None:
    numeros = so_digitos(valor)
    if not numeros:
        return None
    if len(numeros) not in (9, 11):
        raise RegraNegocioError("RENAVAM deve ter 9 ou 11 dígitos.")
    return numeros.zfill(11)


def ano_fabricacao(valor: int | str | None, hoje: date | None = None) -> int:
    hoje = hoje or date.today()
    try:
        ano = int(valor)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        raise RegraNegocioError("Ano de fabricação inválido.") from None
    if not ANO_MINIMO <= ano <= hoje.year + 1:
        raise RegraNegocioError(f"Ano de fabricação deve estar entre {ANO_MINIMO} e {hoje.year + 1}.")
    return ano


def ano_modelo(valor: int | str | None, fabricacao: int) -> int:
    try:
        ano = int(valor)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        raise RegraNegocioError("Ano do modelo inválido.") from None
    if ano not in (fabricacao, fabricacao + 1):
        raise RegraNegocioError("Ano do modelo deve ser igual ao de fabricação ou o seguinte.")
    return ano


def km(valor: int | str | None) -> int:
    try:
        quilometragem = int(valor or 0)
    except (TypeError, ValueError):
        raise RegraNegocioError("Quilometragem inválida.") from None
    if quilometragem < 0:
        raise RegraNegocioError("Quilometragem não pode ser negativa.")
    return quilometragem


def dinheiro(valor: Decimal | int | float | str | None) -> Decimal:
    """Converte para Decimal com 2 casas. Aceita '1.234,56', '1234,56' e '1234.56'."""
    if isinstance(valor, Decimal):
        quantia = valor
    elif isinstance(valor, (int, float)):
        quantia = Decimal(str(valor))
    else:
        texto = (valor or "").strip().replace("R$", "").replace(" ", "")
        if "," in texto:
            texto = texto.replace(".", "").replace(",", ".")
        try:
            quantia = Decimal(texto)
        except InvalidOperation:
            raise RegraNegocioError("Valor monetário inválido.") from None
    if not quantia.is_finite():
        raise RegraNegocioError("Valor monetário inválido.")
    return quantia.quantize(Decimal("0.01"))


def preco(valor: Decimal | int | float | str | None) -> Decimal:
    quantia = dinheiro(valor)
    if quantia <= 0:
        raise RegraNegocioError("Preço deve ser maior que zero.")
    return quantia


def estoque_minimo(valor: int | str | None) -> int:
    try:
        quantidade = int(valor if valor not in (None, "") else 0)
    except (TypeError, ValueError):
        raise RegraNegocioError("Estoque mínimo deve ser um número inteiro.") from None
    if quantidade < 0:
        raise RegraNegocioError("Estoque mínimo não pode ser negativo.")
    return quantidade


def opcao(valor: str | None, permitidos: dict[str, str] | tuple[str, ...], campo: str, obrigatorio: bool = True) -> str | None:
    valor = (valor or "").strip()
    if not valor and not obrigatorio:
        return None
    if valor not in permitidos:
        raise RegraNegocioError(f"{campo} inválido.")
    return valor
