from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone


class Aluno(models.Model):
    """Perfil de aluno associado a uma Pessoa já existente."""

    pessoa = models.OneToOneField(
        "pessoas.Pessoa",
        on_delete=models.PROTECT,
        related_name="perfil_aluno",
        verbose_name="Pessoa",
    )
    ativo = models.BooleanField(default=True, verbose_name="Cadastro ativo")
    observacoes = models.TextField(
        blank=True,
        verbose_name="Observações administrativas",
        help_text="Não registrar dados de saúde neste campo.",
    )
    criado_em = models.DateTimeField(auto_now_add=True, verbose_name="Criado em")
    atualizado_em = models.DateTimeField(auto_now=True, verbose_name="Atualizado em")

    class Meta:
        db_table = "alunos"
        verbose_name = "Aluno"
        verbose_name_plural = "Alunos"
        ordering = ["pessoa__nome_completo"]

    def clean(self):
        super().clean()
        if self.pessoa_id and not self.pessoa.cpf:
            raise ValidationError({"pessoa": "A pessoa precisa possuir CPF cadastrado."})

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "A exclusão física de aluno não é permitida. Utilize a inativação administrativa."
        )

    def __str__(self):
        return self.pessoa.nome_completo


class ResponsavelAluno(models.Model):
    class Situacao(models.TextChoices):
        ATIVO = "ATIVO", "Ativo"
        SUSPENSO = "SUSPENSO", "Suspenso"
        ENCERRADO = "ENCERRADO", "Encerrado"

    responsavel = models.ForeignKey(
        "responsaveis.Responsavel",
        on_delete=models.PROTECT,
        related_name="vinculos_alunos",
        verbose_name="Responsável",
    )
    aluno = models.ForeignKey(
        Aluno,
        on_delete=models.PROTECT,
        related_name="vinculos_responsaveis",
        verbose_name="Aluno",
    )
    parentesco = models.CharField(max_length=40, blank=True, verbose_name="Parentesco")
    responsabilidade_legal = models.BooleanField(
        default=False,
        verbose_name="Responsabilidade legal",
        help_text="Este campo não concede permissões de acesso automaticamente.",
    )
    situacao = models.CharField(
        max_length=20,
        choices=Situacao.choices,
        default=Situacao.ATIVO,
        verbose_name="Situação",
    )
    data_inicio = models.DateTimeField(default=timezone.now, verbose_name="Início da vigência")
    data_fim = models.DateTimeField(null=True, blank=True, verbose_name="Fim da vigência")
    motivo_encerramento = models.TextField(blank=True, verbose_name="Motivo do encerramento")
    validado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="vinculos_aluno_validados",
        verbose_name="Validado por",
    )
    criado_em = models.DateTimeField(auto_now_add=True, verbose_name="Criado em")
    atualizado_em = models.DateTimeField(auto_now=True, verbose_name="Atualizado em")

    class Meta:
        db_table = "responsaveis_alunos"
        verbose_name = "Vínculo entre responsável e aluno"
        verbose_name_plural = "Vínculos entre responsáveis e alunos"
        ordering = ["aluno_id", "responsavel_id", "-data_inicio"]
        indexes = [
            models.Index(fields=["aluno", "situacao"], name="idx_resp_aluno_sit"),
            models.Index(fields=["responsavel", "situacao"], name="idx_resp_resp_sit"),
        ]

    def clean(self):
        super().clean()
        if self.situacao == self.Situacao.ATIVO and self.data_fim is not None:
            raise ValidationError({"data_fim": "Vínculo ativo não pode possuir data de fim."})
        if self.situacao != self.Situacao.ATIVO and self.data_fim is None:
            raise ValidationError({"data_fim": "Vínculo suspenso ou encerrado precisa de data de fim."})
        if self.situacao == self.Situacao.ENCERRADO and not self.motivo_encerramento.strip():
            raise ValidationError({"motivo_encerramento": "Informe o motivo do encerramento."})

    def delete(self, *args, **kwargs):
        raise ValidationError("O histórico de vínculos não pode ser excluído fisicamente.")

    def __str__(self):
        return f"{self.responsavel} → {self.aluno} ({self.get_situacao_display()})"


class PermissaoResponsavelAluno(models.Model):
    class Codigo(models.TextChoices):
        CONSULTAR_CADASTRO = "consultar_cadastro", "Consultar cadastro"
        RESERVAR = "reservar", "Realizar reservas"
        CONSULTAR_PAGAMENTOS = "consultar_pagamentos", "Consultar pagamentos"
        CONSULTAR_DOCUMENTOS = "consultar_documentos", "Consultar documentos"
        AUTORIZAR_DOCUMENTOS = "autorizar_documentos", "Autorizar documentos"
        AUTORIZAR_EVENTO = "autorizar_evento", "Autorizar participação em evento"

    responsavel_aluno = models.ForeignKey(
        ResponsavelAluno,
        on_delete=models.PROTECT,
        related_name="permissoes",
        verbose_name="Vínculo familiar",
    )
    codigo_permissao = models.CharField(
        max_length=50,
        choices=Codigo.choices,
        verbose_name="Permissão",
    )
    concedida = models.BooleanField(default=True, verbose_name="Concedida")
    inicio_vigencia = models.DateTimeField(default=timezone.now, verbose_name="Início da vigência")
    fim_vigencia = models.DateTimeField(null=True, blank=True, verbose_name="Fim da vigência")
    concedida_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="permissoes_aluno_concedidas",
        verbose_name="Decisão registrada por",
    )
    justificativa = models.TextField(blank=True, verbose_name="Justificativa")
    criado_em = models.DateTimeField(auto_now_add=True, verbose_name="Criado em")

    class Meta:
        db_table = "permissoes_responsaveis_alunos"
        verbose_name = "Permissão de responsável sobre aluno"
        verbose_name_plural = "Permissões de responsáveis sobre alunos"
        ordering = ["responsavel_aluno_id", "codigo_permissao", "-inicio_vigencia"]
        indexes = [
            models.Index(
                fields=["responsavel_aluno", "codigo_permissao", "fim_vigencia"],
                name="idx_perm_vinc_cod_fim",
            ),
        ]

    def clean(self):
        super().clean()
        if self.fim_vigencia is not None and self.fim_vigencia < self.inicio_vigencia:
            raise ValidationError({"fim_vigencia": "O fim da vigência não pode anteceder o início."})

    def delete(self, *args, **kwargs):
        raise ValidationError("O histórico de permissões não pode ser excluído fisicamente.")

    def __str__(self):
        estado = "Concedida" if self.concedida else "Negada"
        return f"{self.get_codigo_permissao_display()} — {estado}"
