
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone
from .validators import (
    validar_tamanho_documento_saude,
    validar_tipo_documento_saude,
)
from .storage import PrivateHealthStorage
from pathlib import Path

def caminho_documento_saude(instance, filename):
    """
    Gera um nome aleatório, sem expor dados do aluno
    ou informações do arquivo original.
    Preserva somente a extensão do arquivo.
    """
    extensao = Path(filename).suffix.lower()
    nome_arquivo = uuid.uuid4().hex

    return f"saude/documentos/{nome_arquivo}{extensao}"

class FichaSaudeAluno(models.Model):

    class Situacao(models.TextChoices):
        ATIVA = "ATIVA", "Ativa"
        ARQUIVADA = "ARQUIVADA", "Arquivada"

    aluno = models.OneToOneField(
        "alunos.Aluno",
        on_delete=models.PROTECT,
        related_name="ficha_saude",
    )

    versao_atual = models.ForeignKey(
        "VersaoFichaSaude",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )

    situacao = models.CharField(
        max_length=15,
        choices=Situacao.choices,
        default=Situacao.ATIVA,
    )

    criada_em = models.DateTimeField(auto_now_add=True)
    atualizada_em = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "fichas_saude_aluno"
        verbose_name = "Ficha de saúde do aluno"
        verbose_name_plural = "Fichas de saúde dos alunos"

    def clean(self):
        super().clean()

        if self.versao_atual_id:
            if self.versao_atual.ficha_id != self.pk:
                raise ValidationError({
                    "versao_atual": "A versão informada pertence a outra ficha."
                })

            if self.versao_atual.situacao_validacao != VersaoFichaSaude.Situacao.VALIDADA:
                raise ValidationError({
                    "versao_atual": "A versão atual precisa estar validada."
                })

    def __str__(self):
        return f"Ficha de saúde — Aluno {self.aluno_id}"


class VersaoFichaSaude(models.Model):

    class TipoSanguineo(models.TextChoices):
        A_POSITIVO = "A+", "A+"
        A_NEGATIVO = "A-", "A-"
        B_POSITIVO = "B+", "B+"
        B_NEGATIVO = "B-", "B-"
        AB_POSITIVO = "AB+", "AB+"
        AB_NEGATIVO = "AB-", "AB-"
        O_POSITIVO = "O+", "O+"
        O_NEGATIVO = "O-", "O-"
        NAO_INFORMADO = "NI", "Não informado"

    class Origem(models.TextChoices):
        RESPONSAVEL = "RESPONSAVEL", "Responsável"
        ADMINISTRACAO = "ADMINISTRACAO", "Administração"

    class Situacao(models.TextChoices):
        PENDENTE = "PENDENTE", "Pendente"
        VALIDADA = "VALIDADA", "Validada"
        RECUSADA = "RECUSADA", "Recusada"

    ficha = models.ForeignKey(
        FichaSaudeAluno,
        on_delete=models.PROTECT,
        related_name="versoes",
    )

    numero_versao = models.PositiveIntegerField()

    tipo_sanguineo = models.CharField(
        max_length=3,
        choices=TipoSanguineo.choices,
        blank=True,
    )

    alergias = models.TextField(blank=True)
    restricoes_alimentares = models.TextField(blank=True)
    condicoes_relevantes = models.TextField(blank=True)
    medicamentos_continuos = models.TextField(blank=True)
    contato_emergencia = models.CharField(max_length=200, blank=True)
    observacoes = models.TextField(blank=True)

    origem_atualizacao = models.CharField(
        max_length=15,
        choices=Origem.choices,
    )

    situacao_validacao = models.CharField(
        max_length=10,
        choices=Situacao.choices,
        default=Situacao.PENDENTE,
    )

    enviado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="versoes_saude_enviadas",
    )

    validado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="versoes_saude_analisadas",
    )

    justificativa_recusa = models.TextField(blank=True)

    criado_em = models.DateTimeField(auto_now_add=True)
    validado_em = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "versoes_ficha_saude"
        verbose_name = "Versão da ficha de saúde"
        verbose_name_plural = "Versões das fichas de saúde"
        ordering = ["ficha_id", "numero_versao"]
        constraints = [
            models.UniqueConstraint(
                fields=["ficha", "numero_versao"],
                name="uq_versao_ficha_saude",
            ),
        ]

    def clean(self):
        super().clean()

        if self.numero_versao < 1:
            raise ValidationError({
                "numero_versao": "O número da versão deve ser maior que zero."
            })

        if self.situacao_validacao == self.Situacao.PENDENTE:
            if self.validado_por_id or self.validado_em:
                raise ValidationError(
                    "Uma versão pendente não pode possuir dados de validação."
                )

        if self.situacao_validacao in (
            self.Situacao.VALIDADA,
            self.Situacao.RECUSADA,
        ):
            if not self.validado_por_id or not self.validado_em:
                raise ValidationError(
                    "Uma versão analisada deve possuir responsável e data de análise."
                )

        if (
            self.situacao_validacao == self.Situacao.RECUSADA
            and not self.justificativa_recusa.strip()
        ):
            raise ValidationError({
                "justificativa_recusa": "Informe o motivo da recusa."
            })

    def __str__(self):
        return f"Versão {self.numero_versao} — Ficha {self.ficha_id}"


class DocumentoSaude(models.Model):

    class Categoria(models.TextChoices):
        ATESTADO = "ATESTADO", "Atestado"
        LAUDO = "LAUDO", "Laudo"
        EXAME = "EXAME", "Exame"
        RECEITA = "RECEITA", "Receita"
        OUTRO = "OUTRO", "Outro"

    class Situacao(models.TextChoices):
        PENDENTE = "PENDENTE", "Pendente"
        APROVADO = "APROVADO", "Aprovado"
        RECUSADO = "RECUSADO", "Recusado"
        VENCIDO = "VENCIDO", "Vencido"

    aluno = models.ForeignKey(
        "alunos.Aluno",
        on_delete=models.PROTECT,
        related_name="documentos_saude",
    )

    arquivo = models.FileField(
        upload_to=caminho_documento_saude,
        storage=PrivateHealthStorage(),
        validators=[
            validar_tamanho_documento_saude,
            validar_tipo_documento_saude,
        ],
    )

    categoria = models.CharField(
        max_length=15,
        choices=Categoria.choices,
    )

    descricao = models.CharField(max_length=255, blank=True)

    data_documento = models.DateField(null=True, blank=True)
    validade = models.DateField(null=True, blank=True)

    situacao = models.CharField(
        max_length=10,
        choices=Situacao.choices,
        default=Situacao.PENDENTE,
    )

    enviado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="documentos_saude_enviados",
    )

    analisado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="documentos_saude_analisados",
    )

    analisado_em = models.DateTimeField(null=True, blank=True)
    justificativa_analise = models.TextField(blank=True)

    substitui = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="substituicoes",
    )

    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "documentos_saude"
        verbose_name = "Documento de saúde"
        verbose_name_plural = "Documentos de saúde"
        ordering = ["-criado_em"]
        indexes = [
            models.Index(
                fields=["aluno", "situacao"],
                name="idx_doc_saude_aluno_sit",
            ),
        ]

    def clean(self):
        super().clean()

        if self.data_documento and self.validade:
            if self.validade < self.data_documento:
                raise ValidationError({
                    "validade": "A validade não pode anteceder a data do documento."
                })

        if self.substitui_id and self.substitui.aluno_id != self.aluno_id:
            raise ValidationError({
                "substitui": "O documento substituído deve pertencer ao mesmo aluno."
            })

        if self.situacao == self.Situacao.PENDENTE:
            if self.analisado_por_id or self.analisado_em:
                raise ValidationError(
                    "Um documento pendente não pode possuir dados de análise."
                )

        if self.situacao in (
            self.Situacao.APROVADO,
            self.Situacao.RECUSADO,
        ):
            if not self.analisado_por_id or not self.analisado_em:
                raise ValidationError(
                    "Um documento analisado deve possuir responsável e data."
                )

        if (
            self.situacao == self.Situacao.RECUSADO
            and not self.justificativa_analise.strip()
        ):
            raise ValidationError({
                "justificativa_analise": "Informe o motivo da recusa."
            })

    def __str__(self):
        return f"{self.get_categoria_display()} — Aluno {self.aluno_id}"


class PermissaoAcessoSaude(models.Model):

    class Codigo(models.TextChoices):
        CONSULTAR_FICHA = "CONSULTAR_FICHA", "Consultar ficha de saúde"
        CONSULTAR_DOCUMENTO = "CONSULTAR_DOCUMENTO", "Consultar documentos de saúde"
        ENVIAR_ATUALIZACAO = "ENVIAR_ATUALIZACAO", "Enviar atualização"
        ENVIAR_DOCUMENTO = "ENVIAR_DOCUMENTO", "Enviar documento de saúde"

    vinculo = models.ForeignKey(
        "alunos.ResponsavelAluno",
        on_delete=models.PROTECT,
        related_name="permissoes_saude",
    )

    codigo = models.CharField(
        max_length=25,
        choices=Codigo.choices,
    )

    concedida = models.BooleanField(default=False)

    inicio_vigencia = models.DateTimeField(default=timezone.now)
    fim_vigencia = models.DateTimeField(null=True, blank=True)

    concedida_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="permissoes_saude_concedidas",
    )

    justificativa = models.TextField(blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "permissoes_acesso_saude"
        verbose_name = "Permissão de acesso à saúde"
        verbose_name_plural = "Permissões de acesso à saúde"
        indexes = [
            models.Index(
                fields=["vinculo", "codigo", "concedida"],
                name="idx_perm_saude_vinc_cod",
            ),
        ]

    def clean(self):
        super().clean()

        if self.fim_vigencia and self.fim_vigencia < self.inicio_vigencia:
            raise ValidationError({
                "fim_vigencia": "O fim da vigência não pode anteceder o início."
            })

    def __str__(self):
        return f"{self.get_codigo_display()} — Vínculo {self.vinculo_id}"


class HistoricoAcessoSaude(models.Model):

    class Acao(models.TextChoices):
        CONSULTA = "CONSULTA", "Consulta"
        ALTERACAO = "ALTERACAO", "Alteração"
        DOWNLOAD = "DOWNLOAD", "Download"
        ENVIO = "ENVIO", "Envio"
        VALIDACAO = "VALIDACAO", "Validação"
        RECUSA = "RECUSA", "Recusa"

    aluno = models.ForeignKey(
        "alunos.Aluno",
        on_delete=models.PROTECT,
        related_name="historico_acessos_saude",
    )

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="historico_acessos_saude",
    )

    acao = models.CharField(
        max_length=12,
        choices=Acao.choices,
    )

    detalhes = models.CharField(max_length=255, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "historico_acesso_saude"
        verbose_name = "Histórico de acesso à saúde"
        verbose_name_plural = "Históricos de acesso à saúde"
        ordering = ["-criado_em"]
        indexes = [
            models.Index(
                fields=["aluno", "criado_em"],
                name="idx_hist_saude_aluno_data",
            ),
            models.Index(
                fields=["usuario", "criado_em"],
                name="idx_hist_saude_usuario_data",
            ),
        ]

    def __str__(self):
        return f"{self.get_acao_display()} — Aluno {self.aluno_id}"
