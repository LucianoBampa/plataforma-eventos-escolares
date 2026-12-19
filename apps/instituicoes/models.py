
from django.db import models

from apps.instituicoes.validators import (
    validar_cnpj,
    normalizar_cnpj,
)


class Instituicao(models.Model):

    razao_social = models.CharField(
        max_length=200,
        verbose_name="Razão social"
    )

    nome_fantasia = models.CharField(
        max_length=200,
        verbose_name="Nome fantasia"
    )

    cnpj = models.CharField(
        max_length=18,
        unique=True,
        validators=[validar_cnpj],
        verbose_name="CNPJ"
    )

    email = models.EmailField(
        verbose_name="E-mail"
    )

    telefone = models.CharField(
        max_length=20,
        verbose_name="Telefone"
    )

    cep = models.CharField(
        max_length=9,
        verbose_name="CEP"
    )

    logradouro = models.CharField(
        max_length=200,
        verbose_name="Logradouro"
    )

    numero = models.CharField(
        max_length=20,
        verbose_name="Número"
    )

    complemento = models.CharField(
        max_length=100,
        blank=True,
        verbose_name="Complemento"
    )

    bairro = models.CharField(
        max_length=100,
        verbose_name="Bairro"
    )

    cidade = models.CharField(
        max_length=100,
        verbose_name="Cidade"
    )

    estado = models.CharField(
        max_length=2,
        verbose_name="Estado (UF)"
    )

    ativa = models.BooleanField(
        default=True,
        verbose_name="Instituição ativa"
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
        db_table = "instituicoes"
        verbose_name = "Instituição"
        verbose_name_plural = "Instituições"
        ordering = ["nome_fantasia"]

    def clean(self):
        super().clean()

        self.cnpj = normalizar_cnpj(self.cnpj)

        validar_cnpj(self.cnpj)

    def save(self, *args, **kwargs):
        self.cnpj = normalizar_cnpj(self.cnpj)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.nome_fantasia



class VinculoInstituicao(models.Model):

    class Perfil(models.TextChoices):
        ADMINISTRADOR = "ADMIN", "Administrador"
        COLABORADOR = "COLAB", "Colaborador"

    usuario = models.ForeignKey(
        "usuarios.Usuario",
        on_delete=models.PROTECT,
        related_name="vinculos_instituicoes",
        verbose_name="Usuário"
    )

    instituicao = models.ForeignKey(
        Instituicao,
        on_delete=models.PROTECT,
        related_name="vinculos_usuarios",
        verbose_name="Instituição"
    )

    perfil = models.CharField(
        max_length=5,
        choices=Perfil.choices,
        default=Perfil.COLABORADOR,
        verbose_name="Perfil"
    )

    ativo = models.BooleanField(
        default=True,
        verbose_name="Vínculo ativo"
    )

    criado_em = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Criado em"
    )

    atualizado_em = models.DateTimeField(
        auto_now=True,
        verbose_name="Atualizado em"
    )

    class Meta:
        db_table = "vinculos_instituicoes"
        verbose_name = "Vínculo com instituição"
        verbose_name_plural = "Vínculos com instituições"
        ordering = ["instituicao", "usuario"]

        constraints = [
            models.UniqueConstraint(
                fields=["usuario", "instituicao"],
                name="unique_usuario_instituicao"
            )
        ]

    def __str__(self):
        return (
            f"{self.usuario.email} - "
            f"{self.instituicao.nome_fantasia} "
            f"({self.get_perfil_display()})"
        )
