
from django.db import models

from apps.pessoas.validators import (
    validar_cpf,
    normalizar_cpf,
)


class Pessoa(models.Model):

    nome_completo = models.CharField(
        max_length=200,
        verbose_name="Nome completo"
    )

    cpf = models.CharField(
        max_length=14,
        unique=True,
        validators=[validar_cpf],
        verbose_name="CPF"
    )

    data_nascimento = models.DateField(
        null=True,
        blank=True,
        verbose_name="Data de nascimento"
    )

    telefone_celular = models.CharField(
        max_length=20,
        blank=True,
        verbose_name="Telefone celular"
    )

    criada_em = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Criada em"
    )

    atualizada_em = models.DateTimeField(
        auto_now=True,
        verbose_name="Atualizada em"
    )

    class Meta:
        db_table = "pessoas"
        verbose_name = "Pessoa"
        verbose_name_plural = "Pessoas"
        ordering = ["nome_completo"]

    def clean(self):
        super().clean()
        self.cpf = normalizar_cpf(self.cpf)
        validar_cpf(self.cpf)

    def save(self, *args, **kwargs):
        self.cpf = normalizar_cpf(self.cpf)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.nome_completo
