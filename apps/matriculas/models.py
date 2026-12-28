
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q
from django.utils import timezone


class Matricula(models.Model):

    class Situacao(models.TextChoices):
        ATIVA = "ATIVA", "Ativa"
        TRANSFERIDA = "TRANSFERIDA", "Transferida"
        ENCERRADA = "ENCERRADA", "Encerrada"
        CANCELADA = "CANCELADA", "Cancelada"

    aluno = models.ForeignKey(
        "alunos.Aluno",
        on_delete=models.PROTECT,
        related_name="matriculas",
        verbose_name="Aluno",
    )

    instituicao = models.ForeignKey(
        "instituicoes.Instituicao",
        on_delete=models.PROTECT,
        related_name="matriculas",
        verbose_name="Instituição de origem",
    )

    instituicao_destino = models.ForeignKey(
        "instituicoes.Instituicao",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="matriculas_transferidas",
        verbose_name="Instituição de destino",
    )

    codigo = models.CharField(
        max_length=30,
        unique=True,
        verbose_name="Código da matrícula",
    )

    data_inicio = models.DateField(
        default=timezone.localdate,
        verbose_name="Data de início",
    )

    data_fim = models.DateField(
        null=True,
        blank=True,
        verbose_name="Data de encerramento",
    )

    situacao = models.CharField(
        max_length=20,
        choices=Situacao.choices,
        default=Situacao.ATIVA,
        verbose_name="Situação",
    )

    matricula_ativa_aluno = models.ForeignKey(
        "alunos.Aluno",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        editable=False,
        related_name="+",
        verbose_name="Controle de matrícula ativa",
    )

    motivo_encerramento = models.TextField(
        blank=True,
        verbose_name="Motivo do encerramento",
    )

    encerrada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="matriculas_encerradas",
        verbose_name="Responsável pelo encerramento",
    )

    criada_em = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Criada em",
    )

    atualizada_em = models.DateTimeField(
        auto_now=True,
        verbose_name="Atualizada em",
    )

    class Meta:
        db_table = "matriculas"
        verbose_name = "Matrícula"
        verbose_name_plural = "Matrículas"
        ordering = ["-data_inicio", "aluno_id"]

        constraints = [
            models.UniqueConstraint(
                fields=["matricula_ativa_aluno"],
                name="unique_matricula_ativa_aluno",
            ),
            models.CheckConstraint(
                condition=(
                    (
                        Q(situacao="ATIVA")
                        & Q(data_fim__isnull=True)
                        & Q(matricula_ativa_aluno=F("aluno"))
                        & Q(instituicao_destino__isnull=True)
                    )
                    |
                    (
                        Q(situacao="TRANSFERIDA")
                        & Q(data_fim__isnull=False)
                        & Q(matricula_ativa_aluno__isnull=True)
                        & Q(instituicao_destino__isnull=False)
                        & ~Q(instituicao_destino=F("instituicao"))
                    )
                    |
                    (
                        Q(situacao="ENCERRADA")
                        & Q(data_fim__isnull=False)
                        & Q(matricula_ativa_aluno__isnull=True)
                        & Q(instituicao_destino__isnull=True)
                    )
                    |
                    (
                        Q(situacao="CANCELADA")
                        & Q(data_fim__isnull=False)
                        & Q(matricula_ativa_aluno__isnull=True)
                        & Q(instituicao_destino__isnull=True)
                    )
                ),
                name="ck_matricula_estado_consistente",
            ),
        ]

    def clean(self):
        super().clean()

        if (
            self.data_fim
            and self.data_fim < self.data_inicio
            and self.situacao != self.Situacao.CANCELADA
        ):
            raise ValidationError({
                "data_fim": "A data de encerramento não pode anteceder o início."
            })

        if self.situacao == self.Situacao.ATIVA:
            if self.data_fim is not None:
                raise ValidationError({
                    "data_fim": "Matrícula ativa não pode possuir data de encerramento."
                })

            if self.instituicao_destino_id is not None:
                raise ValidationError({
                    "instituicao_destino": "Matrícula ativa não pode possuir instituição de destino."
                })

            if self.aluno_id:
                self.matricula_ativa_aluno_id = self.aluno_id

        elif self.situacao == self.Situacao.TRANSFERIDA:
            if self.data_fim is None:
                raise ValidationError({
                    "data_fim": "Transferência precisa possuir data de encerramento."
                })

            if not self.instituicao_destino_id:
                raise ValidationError({
                    "instituicao_destino": "Informe a instituição de destino da transferência."
                })

            if self.instituicao_destino_id == self.instituicao_id:
                raise ValidationError({
                    "instituicao_destino": "A instituição de destino deve ser diferente da origem."
                })

            self.matricula_ativa_aluno = None

        elif self.situacao in (
            self.Situacao.ENCERRADA,
            self.Situacao.CANCELADA,
        ):
            if self.data_fim is None:
                raise ValidationError({
                    "data_fim": "Matrícula encerrada ou cancelada precisa possuir data de encerramento."
                })

            if self.instituicao_destino_id is not None:
                raise ValidationError({
                    "instituicao_destino": "Somente uma transferência pode possuir instituição de destino."
                })

            self.matricula_ativa_aluno = None

        else:
            raise ValidationError({
                "situacao": "Situação de matrícula inválida."
            })

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "A exclusão física de matrícula não é permitida. "
            "Utilize o encerramento administrativo."
        )

    def __str__(self):
        return f"{self.codigo} - {self.aluno} - {self.instituicao}"
