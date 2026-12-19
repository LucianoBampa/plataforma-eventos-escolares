
import re

from django.core.exceptions import ValidationError


def normalizar_cnpj(valor):
    """
    Remove a pontuação e converte letras para maiúsculas.
    """
    if not isinstance(valor, str):
        return ""

    return (
        valor.strip()
        .replace(".", "")
        .replace("/", "")
        .replace("-", "")
        .upper()
    )


def calcular_digito_verificador(base):
    """
    Calcula um dígito verificador pelo módulo 11.
    Compatível com CNPJ numérico e alfanumérico.
    """
    pesos = [2, 3, 4, 5, 6, 7, 8, 9]

    soma = sum(
        (ord(caractere) - 48) * pesos[indice % 8]
        for indice, caractere in enumerate(reversed(base))
    )

    resto = soma % 11

    return str(0 if resto < 2 else 11 - resto)


def validar_cnpj(valor):
    """
    Valida o formato e os dígitos verificadores do CNPJ.
    """

    cnpj = normalizar_cnpj(valor)

    if not re.fullmatch(r"[A-Z0-9]{12}[0-9]{2}", cnpj):
        raise ValidationError(
            "O CNPJ deve possuir 14 caracteres válidos."
        )

    if len(set(cnpj)) == 1:
        raise ValidationError("CNPJ inválido.")

    primeiro_digito = calcular_digito_verificador(cnpj[:12])

    segundo_digito = calcular_digito_verificador(
        cnpj[:12] + primeiro_digito
    )

    digitos_calculados = primeiro_digito + segundo_digito

    if cnpj[-2:] != digitos_calculados:
        raise ValidationError(
            "CNPJ inválido. Verifique os dígitos verificadores."
        )
