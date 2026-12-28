
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.alunos.models import Aluno
from apps.instituicoes.models import Instituicao
from apps.matriculas.models import Matricula
from apps.usuarios.models import Usuario


def _validar_administrador(administrador):
    if (
        not isinstance(administrador, Usuario)
        or not administrador.is_authenticated
    ):
        raise ValidationError(
            "Operação restrita a administrador autenticado."
        )

    try:
        administrador = Usuario.objects.get(pk=administrador.pk)
    except Usuario.DoesNotExist as erro:
        raise ValidationError("Administrador não encontrado.") from erro

    if not administrador.is_active or not administrador.is_superuser:
        raise ValidationError(
            "Somente administrador geral ativo pode realizar esta operação."
        )

    return administrador


def _obter_aluno_bloqueado(aluno_id):
    try:
        return Aluno.objects.select_for_update().get(pk=aluno_id)
    except Aluno.DoesNotExist as erro:
        raise ValidationError("Aluno não encontrado.") from erro


def _obter_matricula_bloqueada(matricula_id):
    try:
        return Matricula.objects.select_for_update().get(pk=matricula_id)
    except Matricula.DoesNotExist as erro:
        raise ValidationError("Matrícula não encontrada.") from erro


def _obter_matricula_para_operacao(matricula_id):
    try:
        return Matricula.objects.only("id", "aluno_id").get(
            pk=matricula_id
        )
    except Matricula.DoesNotExist as erro:
        raise ValidationError("Matrícula não encontrada.") from erro


def _validar_instituicao(instituicao_id):
    try:
        instituicao = Instituicao.objects.select_for_update().get(
            pk=instituicao_id
        )
    except Instituicao.DoesNotExist as erro:
        raise ValidationError("Instituição não encontrada.") from erro

    if not instituicao.ativa:
        raise ValidationError("A instituição está inativa.")

    return instituicao


def _validar_codigo(codigo):
    if not isinstance(codigo, str) or not codigo.strip():
        raise ValidationError("Informe o código da matrícula.")

    return codigo.strip()


@transaction.atomic
def criar_matricula(
    aluno_id,
    instituicao_id,
    codigo,
    administrador,
    data_inicio=None,
):
    administrador = _validar_administrador(administrador)
    aluno = _obter_aluno_bloqueado(aluno_id)

    if not aluno.ativo:
        raise ValidationError(
            "Não é possível matricular um aluno inativo."
        )

    instituicao = _validar_instituicao(instituicao_id)
    codigo = _validar_codigo(codigo)

    if Matricula.objects.filter(
        matricula_ativa_aluno_id=aluno.pk
    ).exists():
        raise ValidationError(
            "O aluno já possui uma matrícula ativa."
        )

    matricula = Matricula(
        aluno=aluno,
        instituicao=instituicao,
        codigo=codigo,
        data_inicio=data_inicio or timezone.localdate(),
        situacao=Matricula.Situacao.ATIVA,
        matricula_ativa_aluno=aluno,
    )

    try:
        matricula.full_clean()
        matricula.save()
    except (ValidationError, IntegrityError) as erro:
        raise ValidationError(
            "Não foi possível criar a matrícula. "
            "Verifique o código informado e a existência de outra matrícula ativa."
        ) from erro

    return matricula


@transaction.atomic
def transferir_matricula(
    matricula_id,
    instituicao_destino_id,
    novo_codigo,
    administrador,
    data_transferencia=None,
    motivo="",
):
    administrador = _validar_administrador(administrador)

    # Descobre o aluno sem bloquear a matrícula.
    referencia = _obter_matricula_para_operacao(matricula_id)

    # Todas as operações do aluno começam pelo bloqueio do aluno.
    aluno = _obter_aluno_bloqueado(referencia.aluno_id)

    # Depois bloqueia e relê a matrícula.
    matricula_atual = _obter_matricula_bloqueada(matricula_id)

    if matricula_atual.aluno_id != aluno.pk:
        raise ValidationError(
            "A matrícula não corresponde ao aluno informado."
        )

    if matricula_atual.situacao != Matricula.Situacao.ATIVA:
        raise ValidationError(
            "Somente uma matrícula ativa pode ser transferida."
        )

    if not aluno.ativo:
        raise ValidationError("O aluno está inativo.")

    instituicao_destino = _validar_instituicao(
        instituicao_destino_id
    )

    if instituicao_destino.pk == matricula_atual.instituicao_id:
        raise ValidationError(
            "A instituição de destino deve ser diferente da instituição atual."
        )

    novo_codigo = _validar_codigo(novo_codigo)
    data_transferencia = data_transferencia or timezone.localdate()

    if data_transferencia < matricula_atual.data_inicio:
        raise ValidationError(
            "A data da transferência não pode anteceder o início da matrícula."
        )

    # Encerra a matrícula anterior, preservando seu histórico.
    matricula_atual.situacao = Matricula.Situacao.TRANSFERIDA
    matricula_atual.data_fim = data_transferencia
    matricula_atual.instituicao_destino = instituicao_destino
    matricula_atual.matricula_ativa_aluno = None
    matricula_atual.encerrada_por = administrador
    matricula_atual.motivo_encerramento = motivo.strip()

    try:
        matricula_atual.full_clean()
        matricula_atual.save()

        # Cria a matrícula ativa na instituição de destino.
        nova_matricula = Matricula(
            aluno=aluno,
            instituicao=instituicao_destino,
            codigo=novo_codigo,
            data_inicio=data_transferencia,
            situacao=Matricula.Situacao.ATIVA,
            matricula_ativa_aluno=aluno,
        )

        nova_matricula.full_clean()
        nova_matricula.save()

    except (ValidationError, IntegrityError) as erro:
        raise ValidationError(
            "Não foi possível concluir a transferência. "
            "Toda a operação foi revertida."
        ) from erro

    return nova_matricula


@transaction.atomic
def encerrar_matricula(
    matricula_id,
    administrador,
    motivo,
    data_encerramento=None,
):
    administrador = _validar_administrador(administrador)

    if not isinstance(motivo, str) or not motivo.strip():
        raise ValidationError("Informe o motivo do encerramento.")

    referencia = _obter_matricula_para_operacao(matricula_id)
    aluno = _obter_aluno_bloqueado(referencia.aluno_id)
    matricula = _obter_matricula_bloqueada(matricula_id)

    if matricula.aluno_id != aluno.pk:
        raise ValidationError(
            "A matrícula não corresponde ao aluno informado."
        )

    if matricula.situacao != Matricula.Situacao.ATIVA:
        raise ValidationError(
            "Somente uma matrícula ativa pode ser encerrada."
        )

    data_encerramento = data_encerramento or timezone.localdate()

    if data_encerramento < matricula.data_inicio:
        raise ValidationError(
            "A data de encerramento não pode anteceder o início da matrícula."
        )

    matricula.situacao = Matricula.Situacao.ENCERRADA
    matricula.data_fim = data_encerramento
    matricula.matricula_ativa_aluno = None
    matricula.motivo_encerramento = motivo.strip()
    matricula.encerrada_por = administrador

    try:
        matricula.full_clean()
        matricula.save()
    except (ValidationError, IntegrityError) as erro:
        raise ValidationError(
            "Não foi possível encerrar a matrícula."
        ) from erro

    return matricula


@transaction.atomic
def cancelar_matricula(
    matricula_id,
    administrador,
    motivo,
    data_cancelamento=None,
):
    administrador = _validar_administrador(administrador)

    if not isinstance(motivo, str) or not motivo.strip():
        raise ValidationError("Informe o motivo do cancelamento.")

    referencia = _obter_matricula_para_operacao(matricula_id)
    aluno = _obter_aluno_bloqueado(referencia.aluno_id)
    matricula = _obter_matricula_bloqueada(matricula_id)

    if matricula.aluno_id != aluno.pk:
        raise ValidationError(
            "A matrícula não corresponde ao aluno informado."
        )

    if matricula.situacao != Matricula.Situacao.ATIVA:
        raise ValidationError(
            "Somente uma matrícula ativa pode ser cancelada."
        )

    data_cancelamento = data_cancelamento or timezone.localdate()
    matricula.situacao = Matricula.Situacao.CANCELADA
    matricula.data_fim = data_cancelamento
    matricula.matricula_ativa_aluno = None
    matricula.motivo_encerramento = motivo.strip()
    matricula.encerrada_por = administrador

    try:
        matricula.full_clean()
        matricula.save()
    except (ValidationError, IntegrityError) as erro:
        raise ValidationError(
            "Não foi possível cancelar a matrícula."
        ) from erro

    return matricula
