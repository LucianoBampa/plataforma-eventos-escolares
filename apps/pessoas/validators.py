
import re

from django.core.exceptions import ValidationError


def normalizar_cpf(cpf):
    return re.sub(r"\D", "", str(cpf))


def validar_cpf(cpf):

    if not cpf:
        raise ValidationError("O CPF é obrigatório.")

    if not re.fullmatch(r"[\d.\-/\s]+", str(cpf)):
        raise ValidationError("Informe um CPF válido.")

    cpf = normalizar_cpf(cpf)

    if len(cpf) != 11 or cpf == cpf[0] * 11:
        raise ValidationError("Informe um CPF válido.")

    for tamanho in (9, 10):
        soma = sum(
            int(cpf[i]) * (tamanho + 1 - i)
            for i in range(tamanho)
        )

        digito = (soma * 10) % 11
        digito = 0 if digito == 10 else digito

        if digito != int(cpf[tamanho]):
            raise ValidationError("Informe um CPF válido.")
