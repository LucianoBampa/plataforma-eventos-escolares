
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q


class NivelEnsino(models.Model):
    nome = models.CharField(max_length=100, unique=True)
    descricao = models.TextField(blank=True)
    ordem = models.PositiveSmallIntegerField(default=0)
    ativo = models.BooleanField(default=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "niveis_ensino"
        ordering = ["ordem", "nome"]
        verbose_name = "Nível de ensino"
        verbose_name_plural = "Níveis de ensino"

    def __str__(self):
        return self.nome


class NivelInstituicao(models.Model):
    instituicao = models.ForeignKey(
        "instituicoes.Instituicao",
        on_delete=models.PROTECT,
        related_name="niveis_ensino",
    )
    nivel = models.ForeignKey(
        NivelEnsino,
        on_delete=models.PROTECT,
        related_name="instituicoes",
    )
    ativo = models.BooleanField(default=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "niveis_instituicao"
        ordering = ["instituicao", "nivel"]
        constraints = [
            models.UniqueConstraint(
                fields=["instituicao", "nivel"],
                name="unique_nivel_por_instituicao",
            )
        ]

    def __str__(self):
        return f"{self.instituicao} - {self.nivel}"


class AnoLetivo(models.Model):

    class Situacao(models.TextChoices):
        PLANEJADO = "PLANEJADO", "Planejado"
        EM_ANDAMENTO = "EM_ANDAMENTO", "Em andamento"
        ENCERRADO = "ENCERRADO", "Encerrado"

    instituicao = models.ForeignKey(
        "instituicoes.Instituicao",
        on_delete=models.PROTECT,
        related_name="anos_letivos",
    )
    ano = models.PositiveSmallIntegerField()
    data_inicio = models.DateField()
    data_fim = models.DateField()
    situacao = models.CharField(
        max_length=20,
        choices=Situacao.choices,
        default=Situacao.PLANEJADO,
    )
    criado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="anos_letivos_criados",
    )
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "anos_letivos"
        ordering = ["-ano"]
        constraints = [
            models.UniqueConstraint(
                fields=["instituicao", "ano"],
                name="unique_ano_letivo_instituicao",
            ),
            models.CheckConstraint(
                condition=Q(data_fim__gte=models.F("data_inicio")),
                name="ck_ano_letivo_datas",
            ),
        ]

    def clean(self):
        super().clean()

        if self.data_inicio and self.data_fim:
            if self.data_fim < self.data_inicio:
                raise ValidationError({
                    "data_fim": "A data final não pode anteceder a data inicial."
                })

    def __str__(self):
        return f"{self.ano} - {self.instituicao}"


class Turma(models.Model):
    ano_letivo = models.ForeignKey(
        AnoLetivo,
        on_delete=models.PROTECT,
        related_name="turmas",
    )
    nivel_instituicao = models.ForeignKey(
        NivelInstituicao,
        on_delete=models.PROTECT,
        related_name="turmas",
    )
    nome = models.CharField(max_length=100)
    capacidade = models.PositiveSmallIntegerField(null=True, blank=True)
    ativa = models.BooleanField(default=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "turmas"
        ordering = ["ano_letivo", "nome"]
        constraints = [
            models.UniqueConstraint(
                fields=["ano_letivo", "nome"],
                name="unique_turma_por_ano",
            ),
            models.CheckConstraint(
                condition=Q(capacidade__isnull=True) | Q(capacidade__gt=0),
                name="ck_turma_capacidade_positiva",
            ),
        ]

    def clean(self):
        super().clean()

        if (
            self.ano_letivo_id
            and self.nivel_instituicao_id
            and self.ano_letivo.instituicao_id
            != self.nivel_instituicao.instituicao_id
        ):
            raise ValidationError(
                "O nível de ensino deve pertencer à mesma instituição do ano letivo."
            )

        if self.capacidade is not None and self.capacidade <= 0:
            raise ValidationError({
                "capacidade": "A capacidade deve ser maior que zero."
            })

    def __str__(self):
        return f"{self.nome} - {self.ano_letivo.ano}"


class AlocacaoTurma(models.Model):

    class Situacao(models.TextChoices):
        ATIVA = "ATIVA", "Ativa"
        ENCERRADA = "ENCERRADA", "Encerrada"
        TRANSFERIDA = "TRANSFERIDA", "Transferida"
        CANCELADA = "CANCELADA", "Cancelada"

    matricula = models.ForeignKey(
        "matriculas.Matricula",
        on_delete=models.PROTECT,
        related_name="alocacoes_turma",
    )
    turma = models.ForeignKey(
        Turma,
        on_delete=models.PROTECT,
        related_name="alocacoes",
    )
    ano_letivo = models.ForeignKey(
        AnoLetivo,
        on_delete=models.PROTECT,
        related_name="alocacoes_turma",
    )
    matricula_ativa_ano = models.ForeignKey(
        "matriculas.Matricula",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    data_inicio = models.DateField()
    data_fim = models.DateField(null=True, blank=True)
    situacao = models.CharField(
        max_length=20,
        choices=Situacao.choices,
        default=Situacao.ATIVA,
    )
    motivo_encerramento = models.TextField(blank=True)
    criado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="alocacoes_turma_criadas",
    )
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "alocacoes_turma"
        ordering = ["-data_inicio"]
        indexes = [
            models.Index(
                fields=["matricula", "situacao"],
                name="idx_aloc_matricula_sit",
            ),
            models.Index(
                fields=["turma", "situacao"],
                name="idx_aloc_turma_sit",
            ),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["matricula_ativa_ano", "ano_letivo"],
                name="unique_alocacao_ativa_matricula_ano",
            ),
        ]

    def clean(self):
        super().clean()

        if self.data_fim and self.data_fim < self.data_inicio:
            raise ValidationError({
                "data_fim": "A data final não pode anteceder a data inicial."
            })

        if self.matricula_id and self.turma_id:
            if (
                self.matricula.instituicao_id
                != self.turma.ano_letivo.instituicao_id
            ):
                raise ValidationError(
                    "A matrícula e a turma devem pertencer à mesma instituição."
                )

        if (
            self.turma_id
            and self.ano_letivo_id
            and self.turma.ano_letivo_id != self.ano_letivo_id
        ):
            raise ValidationError({
                "ano_letivo": "O ano letivo deve corresponder ao ano letivo da turma."
            })

        if self.situacao == self.Situacao.ATIVA:
            if self.matricula_ativa_ano_id != self.matricula_id:
                raise ValidationError({
                    "matricula_ativa_ano": (
                        "Uma alocação ativa deve utilizar sua própria matrícula "
                        "no campo de controle de unicidade."
                    )
                })
            if self.data_fim is not None:
                raise ValidationError({
                    "data_fim": "Uma alocação ativa não pode possuir data de encerramento."
                })
        else:
            if self.matricula_ativa_ano_id is not None:
                raise ValidationError({
                    "matricula_ativa_ano": (
                        "Uma alocação encerrada não pode ocupar o controle de unicidade."
                    )
                })
            if self.data_fim is None:
                raise ValidationError({
                    "data_fim": "Uma alocação encerrada deve possuir data de encerramento."
                })

    def __str__(self):
        return f"{self.matricula.codigo} - {self.turma}"
