
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.academico.models import (
    NivelEnsino,
    NivelInstituicao,
    AnoLetivo,
    Turma,
    AlocacaoTurma,
)
from apps.instituicoes.models import Instituicao, VinculoInstituicao
from apps.matriculas.models import Matricula
from apps.usuarios.models import Usuario


# ============================================================
# VALIDAÇÃO DE ACESSO
# ============================================================

def _obter_usuario_ativo(usuario):
    if not usuario or not usuario.is_authenticated:
        raise ValidationError("Usuário não autenticado.")

    usuario_db = Usuario.objects.filter(
        pk=usuario.pk,
        is_active=True,
    ).first()

    if not usuario_db:
        raise ValidationError("O usuário não está ativo.")

    return usuario_db

def _validar_acesso_instituicao(usuario, instituicao_id):
    """
    Autoriza o administrador geral ou o administrador
    institucional com vínculo ativo na instituição.
    """
    usuario = _obter_usuario_ativo(usuario)

    if usuario.is_superuser:
        return usuario

    if usuario.tipo_conta != Usuario.TipoConta.INSTITUCIONAL:
        raise ValidationError(
            "Esta operação exige uma conta institucional."
        )

    possui_acesso = VinculoInstituicao.objects.filter(
        usuario_id=usuario.pk,
        instituicao_id=instituicao_id,
        perfil=VinculoInstituicao.Perfil.ADMINISTRADOR,
        ativo=True,
        instituicao__ativa=True,
    ).exists()

    if not possui_acesso:
        raise ValidationError(
            "Você não possui permissão para administrar "
            "a estrutura acadêmica desta instituição."
        )

    return usuario



def _validar_administrador_geral(usuario):
    usuario = _obter_usuario_ativo(usuario)

    if not usuario.is_superuser:
        raise ValidationError(
            "Somente o administrador geral pode executar esta operação."
        )

    return usuario


# ============================================================
# CATÁLOGO GLOBAL DE NÍVEIS DE ENSINO
# ============================================================

@transaction.atomic
def cadastrar_nivel_ensino(nome, administrador, descricao="", ordem=0):
    _validar_administrador_geral(administrador)

    nome = (nome or "").strip()

    if not nome:
        raise ValidationError("O nome do nível de ensino é obrigatório.")

    nivel = NivelEnsino(
        nome=nome,
        descricao=(descricao or "").strip(),
        ordem=ordem,
    )

    nivel.full_clean()
    nivel.save()

    return nivel


# ============================================================
# VÍNCULO DE NÍVEL DE ENSINO À INSTITUIÇÃO
# ============================================================

@transaction.atomic
def vincular_nivel_instituicao(
    instituicao_id,
    nivel_id,
    administrador,
):
    instituicao = Instituicao.objects.select_for_update().get(
        pk=instituicao_id
    )

    administrador = _validar_acesso_instituicao(
        administrador,
        instituicao.pk,
    )

    if not instituicao.ativa:
        raise ValidationError("A instituição está inativa.")

    nivel = NivelEnsino.objects.select_for_update().get(
        pk=nivel_id
    )

    if not nivel.ativo:
        raise ValidationError("O nível de ensino está inativo.")

    vinculo, criado = NivelInstituicao.objects.get_or_create(
        instituicao=instituicao,
        nivel=nivel,
        defaults={"ativo": True},
    )

    if not criado and not vinculo.ativo:
        vinculo.ativo = True
        vinculo.full_clean()
        vinculo.save(update_fields=["ativo", "atualizado_em"])

    return vinculo


# ============================================================
# ANOS LETIVOS
# ============================================================

@transaction.atomic
def criar_ano_letivo(
    instituicao_id,
    ano,
    data_inicio,
    data_fim,
    administrador,
):
    instituicao = Instituicao.objects.select_for_update().get(
        pk=instituicao_id
    )

    administrador = _validar_acesso_instituicao(
        administrador,
        instituicao.pk,
    )

    if not instituicao.ativa:
        raise ValidationError("A instituição está inativa.")

    ano_letivo = AnoLetivo(
        instituicao=instituicao,
        ano=ano,
        data_inicio=data_inicio,
        data_fim=data_fim,
        criado_por=administrador,
    )

    ano_letivo.full_clean()
    ano_letivo.save()

    return ano_letivo


@transaction.atomic
def encerrar_ano_letivo(ano_letivo_id, administrador):
    ano_letivo = AnoLetivo.objects.select_for_update().get(
        pk=ano_letivo_id
    )

    administrador = _validar_acesso_instituicao(
        administrador,
        ano_letivo.instituicao_id,
    )

    if ano_letivo.situacao == AnoLetivo.Situacao.ENCERRADO:
        raise ValidationError("O ano letivo já está encerrado.")

    ano_letivo.situacao = AnoLetivo.Situacao.ENCERRADO
    ano_letivo.full_clean()
    ano_letivo.save(update_fields=["situacao", "atualizado_em"])

    # O encerramento do ano letivo não encerra automaticamente
    # matrículas nem apaga ou encerra o histórico de alocações.

    return ano_letivo


# ============================================================
# TURMAS
# ============================================================

@transaction.atomic
def criar_turma(
    ano_letivo_id,
    nivel_instituicao_id,
    nome,
    administrador,
    capacidade=None,
):
    ano_letivo = AnoLetivo.objects.select_for_update().get(
        pk=ano_letivo_id
    )

    administrador = _validar_acesso_instituicao(
        administrador,
        ano_letivo.instituicao_id,
    )

    if not ano_letivo.instituicao.ativa:
        raise ValidationError("A instituição está inativa.")

    if ano_letivo.situacao == AnoLetivo.Situacao.ENCERRADO:
        raise ValidationError(
            "Não é possível criar turmas em ano letivo encerrado."
        )

    nivel_instituicao = NivelInstituicao.objects.select_for_update().get(
        pk=nivel_instituicao_id
    )

    if not nivel_instituicao.ativo:
        raise ValidationError("O nível de ensino não está ativo.")

    if not nivel_instituicao.nivel.ativo:
        raise ValidationError("O nível de ensino do catálogo está inativo.")

    if nivel_instituicao.instituicao_id != ano_letivo.instituicao_id:
        raise ValidationError(
            "O nível de ensino pertence a outra instituição."
        )

    turma = Turma(
        ano_letivo=ano_letivo,
        nivel_instituicao=nivel_instituicao,
        nome=(nome or "").strip(),
        capacidade=capacidade,
    )

    turma.full_clean()
    turma.save()

    return turma


# ============================================================
# VALIDAÇÕES DE DATA DA ALOCAÇÃO
# ============================================================

def _validar_data_inicio_alocacao(matricula, ano_letivo, data_inicio):
    if data_inicio < matricula.data_inicio:
        raise ValidationError(
            "A alocação não pode começar antes do início da matrícula."
        )

    if data_inicio < ano_letivo.data_inicio:
        raise ValidationError(
            "A alocação não pode começar antes do início do ano letivo."
        )

    if data_inicio > ano_letivo.data_fim:
        raise ValidationError(
            "A alocação não pode começar depois do término do ano letivo."
        )

    if matricula.data_fim and data_inicio > matricula.data_fim:
        raise ValidationError(
            "A alocação não pode começar depois do encerramento da matrícula."
        )


def _validar_data_fim_alocacao(alocacao, data_fim):
    if data_fim < alocacao.data_inicio:
        raise ValidationError(
            "A data de encerramento não pode anteceder o início da alocação."
        )

    if data_fim > alocacao.ano_letivo.data_fim:
        raise ValidationError(
            "A data de encerramento não pode ultrapassar o término do ano letivo."
        )


# ============================================================
# CRIAÇÃO DE ALOCAÇÃO EM TURMA
# ============================================================

@transaction.atomic
def criar_alocacao_turma(
    matricula_id,
    turma_id,
    data_inicio,
    administrador,
):
    # A matrícula é bloqueada primeiro para serializar operações
    # que envolvam a mesma matrícula.
    matricula = Matricula.objects.select_for_update().get(
        pk=matricula_id
    )

    administrador = _validar_acesso_instituicao(
        administrador,
        matricula.instituicao_id,
    )

    if not matricula.aluno.ativo:
        raise ValidationError("O aluno está inativo.")

    if matricula.situacao != Matricula.Situacao.ATIVA:
        raise ValidationError("A matrícula não está ativa.")

    # O bloqueio da turma serializa a contagem de vagas,
    # impedindo que operações simultâneas ultrapassem a capacidade.
    turma = Turma.objects.select_for_update().get(pk=turma_id)

    ano_letivo = AnoLetivo.objects.select_for_update().get(
        pk=turma.ano_letivo_id
    )

    if not turma.ativa:
        raise ValidationError("A turma está inativa.")

    if ano_letivo.situacao == AnoLetivo.Situacao.ENCERRADO:
        raise ValidationError("O ano letivo está encerrado.")

    if not ano_letivo.instituicao.ativa:
        raise ValidationError("A instituição está inativa.")

    if not turma.nivel_instituicao.ativo:
        raise ValidationError("O nível de ensino da turma está inativo.")

    if not turma.nivel_instituicao.nivel.ativo:
        raise ValidationError("O nível de ensino do catálogo está inativo.")

    if matricula.instituicao_id != ano_letivo.instituicao_id:
        raise ValidationError(
            "A matrícula e a turma pertencem a instituições diferentes."
        )

    _validar_data_inicio_alocacao(
        matricula,
        ano_letivo,
        data_inicio,
    )

    if AlocacaoTurma.objects.filter(
        matricula=matricula,
        ano_letivo=ano_letivo,
        situacao=AlocacaoTurma.Situacao.ATIVA,
    ).exists():
        raise ValidationError(
            "A matrícula já possui uma alocação ativa neste ano letivo."
        )

    if turma.capacidade is not None:
        quantidade = AlocacaoTurma.objects.filter(
            turma=turma,
            situacao=AlocacaoTurma.Situacao.ATIVA,
        ).count()

        if quantidade >= turma.capacidade:
            raise ValidationError("A turma atingiu sua capacidade.")

    alocacao = AlocacaoTurma(
        matricula=matricula,
        turma=turma,
        ano_letivo=ano_letivo,
        matricula_ativa_ano=matricula,
        data_inicio=data_inicio,
        situacao=AlocacaoTurma.Situacao.ATIVA,
        criado_por=administrador,
    )

    alocacao.full_clean()
    alocacao.save()

    return alocacao


# ============================================================
# ENCERRAMENTO DE ALOCAÇÃO
# ============================================================

@transaction.atomic
def encerrar_alocacao_turma(
    alocacao_id,
    administrador,
    motivo="",
    data_encerramento=None,
):
    # Identifica a matrícula para manter a ordem de bloqueios.
    matricula_id = AlocacaoTurma.objects.values_list(
        "matricula_id",
        flat=True,
    ).get(pk=alocacao_id)

    matricula = Matricula.objects.select_for_update().get(
        pk=matricula_id
    )

    alocacao = AlocacaoTurma.objects.select_for_update().get(
        pk=alocacao_id
    )

    administrador = _validar_acesso_instituicao(
        administrador,
        alocacao.ano_letivo.instituicao_id,
    )

    if alocacao.situacao != AlocacaoTurma.Situacao.ATIVA:
        raise ValidationError("A alocação não está ativa.")

    data_encerramento = data_encerramento or timezone.localdate()

    _validar_data_fim_alocacao(
        alocacao,
        data_encerramento,
    )

    alocacao.situacao = AlocacaoTurma.Situacao.ENCERRADA
    alocacao.data_fim = data_encerramento
    alocacao.motivo_encerramento = (motivo or "").strip()
    alocacao.matricula_ativa_ano = None

    alocacao.full_clean()
    alocacao.save()

    return alocacao


# ============================================================
# TRANSFERÊNCIA ENTRE TURMAS
# ============================================================

@transaction.atomic
def transferir_alocacao_turma(
    alocacao_id,
    nova_turma_id,
    administrador,
    motivo,
    data_transferencia=None,
):
    # Primeiro identifica a matrícula sem bloqueá-la.
    matricula_id = AlocacaoTurma.objects.values_list(
        "matricula_id",
        flat=True,
    ).get(pk=alocacao_id)

    # Ordem de bloqueio: matrícula, alocação, turma de destino e ano.
    matricula = Matricula.objects.select_for_update().get(
        pk=matricula_id
    )

    alocacao = AlocacaoTurma.objects.select_for_update().get(
        pk=alocacao_id
    )

    administrador = _validar_acesso_instituicao(
        administrador,
        alocacao.ano_letivo.instituicao_id,
    )

    if alocacao.situacao != AlocacaoTurma.Situacao.ATIVA:
        raise ValidationError("A alocação não está ativa.")

    if matricula.situacao != Matricula.Situacao.ATIVA:
        raise ValidationError("A matrícula não está ativa.")

    nova_turma = Turma.objects.select_for_update().get(
        pk=nova_turma_id
    )

    if nova_turma.ano_letivo_id != alocacao.ano_letivo_id:
        raise ValidationError(
            "A transferência deve ocorrer dentro do mesmo ano letivo."
        )

    if nova_turma.pk == alocacao.turma_id:
        raise ValidationError("A matrícula já pertence a esta turma.")

    if not nova_turma.ativa:
        raise ValidationError("A nova turma está inativa.")

    ano_letivo = AnoLetivo.objects.select_for_update().get(
        pk=nova_turma.ano_letivo_id
    )

    if ano_letivo.situacao == AnoLetivo.Situacao.ENCERRADO:
        raise ValidationError("O ano letivo está encerrado.")

    if not ano_letivo.instituicao.ativa:
        raise ValidationError("A instituição está inativa.")

    if not nova_turma.nivel_instituicao.ativo:
        raise ValidationError("O nível de ensino da nova turma está inativo.")

    if not nova_turma.nivel_instituicao.nivel.ativo:
        raise ValidationError(
            "O nível de ensino do catálogo está inativo."
        )

    if matricula.instituicao_id != ano_letivo.instituicao_id:
        raise ValidationError(
            "A matrícula e a nova turma pertencem a instituições diferentes."
        )

    motivo = (motivo or "").strip()

    if not motivo:
        raise ValidationError(
            "Informe o motivo da transferência."
        )

    data_transferencia = data_transferencia or timezone.localdate()

    _validar_data_fim_alocacao(
        alocacao,
        data_transferencia,
    )

    _validar_data_inicio_alocacao(
        matricula,
        ano_letivo,
        data_transferencia,
    )

    if nova_turma.capacidade is not None:
        quantidade = AlocacaoTurma.objects.filter(
            turma=nova_turma,
            situacao=AlocacaoTurma.Situacao.ATIVA,
        ).count()

        if quantidade >= nova_turma.capacidade:
            raise ValidationError("A nova turma atingiu sua capacidade.")

    # Preserva a alocação anterior como histórico.
    alocacao.situacao = AlocacaoTurma.Situacao.TRANSFERIDA
    alocacao.data_fim = data_transferencia
    alocacao.motivo_encerramento = motivo
    alocacao.matricula_ativa_ano = None

    alocacao.full_clean()
    alocacao.save()

    # Cria uma nova alocação, sem apagar o registro anterior.
    nova_alocacao = AlocacaoTurma(
        matricula=matricula,
        turma=nova_turma,
        ano_letivo=ano_letivo,
        matricula_ativa_ano=matricula,
        data_inicio=data_transferencia,
        situacao=AlocacaoTurma.Situacao.ATIVA,
        criado_por=administrador,
    )

    nova_alocacao.full_clean()
    nova_alocacao.save()

    return nova_alocacao
