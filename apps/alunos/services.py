from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.alunos.models import Aluno, PermissaoResponsavelAluno, ResponsavelAluno
from apps.pessoas.models import Pessoa
from apps.responsaveis.models import Responsavel
from apps.usuarios.models import Usuario


def _validar_administrador(administrador):
    if not isinstance(administrador, Usuario) or not administrador.is_authenticated:
        raise ValidationError("Operação restrita a administrador autenticado.")
    try:
        administrador = Usuario.objects.get(pk=administrador.pk)
    except Usuario.DoesNotExist as erro:
        raise ValidationError("Administrador não encontrado.") from erro
    if not administrador.is_active or not administrador.is_superuser:
        raise ValidationError("Somente administrador geral ativo pode realizar esta operação.")
    return administrador


@transaction.atomic
def criar_aluno(pessoa_id, administrador):
    """Cria o perfil de aluno para uma Pessoa existente, sem duplicar CPF."""
    administrador = _validar_administrador(administrador)
    try:
        pessoa = Pessoa.objects.select_for_update().get(pk=pessoa_id)
    except Pessoa.DoesNotExist as erro:
        raise ValidationError("Pessoa não encontrada. Cadastre/valide a pessoa antes de criar o aluno.") from erro

    if Aluno.objects.filter(pessoa=pessoa).exists():
        raise ValidationError("Esta pessoa já possui cadastro de aluno.")

    try:
        aluno = Aluno(pessoa=pessoa)
        aluno.full_clean()
        aluno.save()
        return aluno
    except IntegrityError as erro:
        raise ValidationError("Já existe um cadastro de aluno para esta pessoa.") from erro


@transaction.atomic
def inativar_aluno(aluno_id, administrador, justificativa=""):
    administrador = _validar_administrador(administrador)
    try:
        aluno = Aluno.objects.select_for_update().get(pk=aluno_id)
    except Aluno.DoesNotExist as erro:
        raise ValidationError("Aluno não encontrado.") from erro
    if not aluno.ativo:
        raise ValidationError("O aluno já está inativo.")
    aluno.ativo = False
    if justificativa.strip():
        prefixo = f"Inativação administrativa: {justificativa.strip()}"
        aluno.observacoes = "\n".join(filter(None, [aluno.observacoes, prefixo]))
    aluno.save(update_fields=["ativo", "observacoes", "atualizado_em"])
    return aluno


@transaction.atomic
def criar_vinculo_responsavel_aluno(
    responsavel_id,
    aluno_id,
    administrador,
    parentesco="",
    responsabilidade_legal=False,
):
    administrador = _validar_administrador(administrador)
    try:
        aluno = Aluno.objects.select_for_update().get(pk=aluno_id)
    except Aluno.DoesNotExist as erro:
        raise ValidationError("Aluno não encontrado.") from erro
    try:
        responsavel = Responsavel.objects.select_for_update().get(pk=responsavel_id)
    except Responsavel.DoesNotExist as erro:
        raise ValidationError("Responsável não encontrado.") from erro

    if not aluno.ativo:
        raise ValidationError("Não é possível vincular responsável a aluno inativo.")
    if not responsavel.ativo or not responsavel.usuario.is_active:
        raise ValidationError("O cadastro/conta do responsável precisa estar ativo.")
    if ResponsavelAluno.objects.filter(
        responsavel=responsavel,
        aluno=aluno,
        situacao=ResponsavelAluno.Situacao.ATIVO,
    ).exists():
        raise ValidationError("Já existe vínculo ativo entre este responsável e este aluno.")

    vinculo = ResponsavelAluno(
        responsavel=responsavel,
        aluno=aluno,
        parentesco=parentesco.strip() if isinstance(parentesco, str) else "",
        responsabilidade_legal=bool(responsabilidade_legal),
        situacao=ResponsavelAluno.Situacao.ATIVO,
        data_inicio=timezone.now(),
        data_fim=None,
        validado_por=administrador,
    )
    vinculo.full_clean()
    try:
        vinculo.save()
    except IntegrityError as erro:
        raise ValidationError("Não foi possível criar o vínculo. Verifique se já existe vínculo ativo.") from erro
    return vinculo


@transaction.atomic
def suspender_vinculo(vinculo_id, administrador, justificativa=""):
    administrador = _validar_administrador(administrador)
    try:
        vinculo = ResponsavelAluno.objects.select_for_update().get(pk=vinculo_id)
    except ResponsavelAluno.DoesNotExist as erro:
        raise ValidationError("Vínculo não encontrado.") from erro
    # O bloqueio da linha-pai serializa criação/reativação do mesmo par no MySQL.
    Aluno.objects.select_for_update().get(pk=vinculo.aluno_id)
    if vinculo.situacao != ResponsavelAluno.Situacao.ATIVO:
        raise ValidationError("Somente vínculo ativo pode ser suspenso.")
    vinculo.situacao = ResponsavelAluno.Situacao.SUSPENSO
    vinculo.data_fim = timezone.now()
    vinculo.validado_por = administrador
    vinculo.save(update_fields=["situacao", "data_fim", "validado_por", "atualizado_em"])
    return vinculo


@transaction.atomic
def encerrar_vinculo(vinculo_id, administrador, motivo):
    administrador = _validar_administrador(administrador)
    if not isinstance(motivo, str) or not motivo.strip():
        raise ValidationError("Informe o motivo do encerramento.")
    try:
        vinculo = ResponsavelAluno.objects.select_for_update().get(pk=vinculo_id)
    except ResponsavelAluno.DoesNotExist as erro:
        raise ValidationError("Vínculo não encontrado.") from erro
    Aluno.objects.select_for_update().get(pk=vinculo.aluno_id)
    if vinculo.situacao == ResponsavelAluno.Situacao.ENCERRADO:
        raise ValidationError("O vínculo já está encerrado.")
    vinculo.situacao = ResponsavelAluno.Situacao.ENCERRADO
    vinculo.data_fim = timezone.now()
    vinculo.motivo_encerramento = motivo.strip()
    vinculo.validado_por = administrador
    vinculo.save(update_fields=[
        "situacao", "data_fim", "motivo_encerramento", "validado_por", "atualizado_em"
    ])
    return vinculo


@transaction.atomic
def reativar_vinculo(vinculo_id, administrador):
    """Reativa criando um novo período; o registro suspenso/encerrado fica preservado."""
    administrador = _validar_administrador(administrador)
    try:
        anterior = ResponsavelAluno.objects.select_for_update().get(pk=vinculo_id)
    except ResponsavelAluno.DoesNotExist as erro:
        raise ValidationError("Vínculo não encontrado.") from erro
    aluno = Aluno.objects.select_for_update().get(pk=anterior.aluno_id)
    responsavel = Responsavel.objects.select_for_update().get(pk=anterior.responsavel_id)

    if anterior.situacao == ResponsavelAluno.Situacao.ATIVO:
        raise ValidationError("O vínculo já está ativo.")
    if not aluno.ativo:
        raise ValidationError("Não é possível reativar vínculo de aluno inativo.")
    if not responsavel.ativo or not responsavel.usuario.is_active:
        raise ValidationError("O cadastro/conta do responsável precisa estar ativo.")
    if ResponsavelAluno.objects.filter(
        aluno=aluno,
        responsavel=responsavel,
        situacao=ResponsavelAluno.Situacao.ATIVO,
    ).exists():
        raise ValidationError("Já existe outro vínculo ativo para este par.")

    novo = ResponsavelAluno(
        responsavel=responsavel,
        aluno=aluno,
        parentesco=anterior.parentesco,
        responsabilidade_legal=anterior.responsabilidade_legal,
        situacao=ResponsavelAluno.Situacao.ATIVO,
        data_inicio=timezone.now(),
        data_fim=None,
        validado_por=administrador,
    )
    novo.full_clean()
    novo.save()
    return novo


@transaction.atomic
def registrar_decisao_permissao(
    vinculo_id,
    codigo_permissao,
    concedida,
    administrador,
    justificativa="",
):
    """Registra concessão/revogação como nova decisão, mantendo decisões anteriores."""
    administrador = _validar_administrador(administrador)
    codigos_validos = {choice[0] for choice in PermissaoResponsavelAluno.Codigo.choices}
    if codigo_permissao not in codigos_validos:
        raise ValidationError("Código de permissão inválido.")
    if not isinstance(concedida, bool):
        raise ValidationError("O campo concedida deve ser verdadeiro ou falso.")
    try:
        vinculo = ResponsavelAluno.objects.select_for_update().get(pk=vinculo_id)
    except ResponsavelAluno.DoesNotExist as erro:
        raise ValidationError("Vínculo familiar não encontrado.") from erro
    if vinculo.situacao != ResponsavelAluno.Situacao.ATIVO:
        raise ValidationError("Só é possível alterar permissões de vínculo ativo.")

    vigente = PermissaoResponsavelAluno.objects.select_for_update().filter(
        responsavel_aluno=vinculo,
        codigo_permissao=codigo_permissao,
        fim_vigencia__isnull=True,
    ).first()
    agora = timezone.now()
    if vigente:
        if vigente.concedida == concedida:
            raise ValidationError("Esta decisão já está vigente.")
        vigente.fim_vigencia = agora
        vigente.save(update_fields=["fim_vigencia"])

    decisao = PermissaoResponsavelAluno(
        responsavel_aluno=vinculo,
        codigo_permissao=codigo_permissao,
        concedida=concedida,
        inicio_vigencia=agora,
        fim_vigencia=None,
        concedida_por=administrador,
        justificativa=justificativa.strip() if isinstance(justificativa, str) else "",
    )
    decisao.full_clean()
    decisao.save()
    return decisao


def responsavel_tem_permissao(responsavel_id, aluno_id, codigo_permissao):
    """Ponto único de autorização para consultas/operações do responsável sobre aluno."""
    return PermissaoResponsavelAluno.objects.filter(
        responsavel_aluno__responsavel_id=responsavel_id,
        responsavel_aluno__aluno_id=aluno_id,
        responsavel_aluno__situacao=ResponsavelAluno.Situacao.ATIVO,
        responsavel_aluno__responsavel__ativo=True,
        responsavel_aluno__responsavel__usuario__is_active=True,
        responsavel_aluno__aluno__ativo=True,
        codigo_permissao=codigo_permissao,
        concedida=True,
        fim_vigencia__isnull=True,
    ).exists()


def exigir_permissao_responsavel(responsavel_id, aluno_id, codigo_permissao):
    if not responsavel_tem_permissao(responsavel_id, aluno_id, codigo_permissao):
        raise ValidationError("Responsável não possui vínculo ativo e permissão para esta operação.")
