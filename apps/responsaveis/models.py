
from django.core.exceptions import ValidationError
from django.db import models


class Responsavel(models.Model):

    usuario = models.OneToOneField(
        "usuarios.Usuario",
        on_delete=models.PROTECT,
        related_name="perfil_responsavel",
        verbose_name="Conta de acesso"
    )

    ativo = models.BooleanField(
        default=True,
        verbose_name="Cadastro ativo"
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
        db_table = "responsaveis"
        verbose_name = "Responsável"
        verbose_name_plural = "Responsáveis"
        ordering = ["usuario"]

    def clean(self):
        super().clean()

        if not self.usuario_id:
            raise ValidationError({
                "usuario": "A conta de acesso é obrigatória."
            })

        if self.usuario.tipo_conta != "RESPONSAVEL":
            raise ValidationError({
                "usuario": "A conta precisa ser do tipo Responsável."
            })

        if not self.usuario.pessoa_id:
            raise ValidationError({
                "usuario": "A conta precisa estar vinculada a uma pessoa."
            })

    def __str__(self):
        return self.usuario.pessoa.nome_completo
