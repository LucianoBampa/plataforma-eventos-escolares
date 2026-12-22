
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from apps.usuarios.models import Usuario

from .models import Instituicao, VinculoInstituicao


def _obter_instituicao(instituicao_id, exigir_ativa=True):
    try:
        instituicao = Instituicao.objects.select_for_update().get(
            pk=instituicao_id
        )
    except Instituicao.DoesNotExist:
        raise ValidationError("Instituição não encontrada.")

    if exigir_ativa and not instituicao.ativa:
        raise ValidationError("A instituição está inativa.")

    return instituicao


def _validar_administrador(administrador, instituicao):
    if not isinstance(administrador, Usuario):
        raise ValidationError("Administrador inválido.")

    try:
        administrador = Usuario.objects.select_for_update().get(
            pk=administrador.pk
        )
    except Usuario.DoesNotExist:
        raise ValidationError("Administrador não encontrado.")

    if not administrador.is_active:
        raise ValidationError("A conta do administrador está inativa.")

    # Administrador geral pode gerenciar qualquer instituição.
    if administrador.is_superuser:
        return administrador

    # Administradores institucionais precisam ter conta institucional.
    if administrador.tipo_conta != Usuario.TipoConta.INSTITUCIONAL:
        raise ValidationError(
            "Somente contas institucionais podem gerenciar vínculos."
        )

    possui_permissao = VinculoInstituicao.objects.filter(
        usuario=administrador,
        instituicao=instituicao,
        perfil=VinculoInstituicao.Perfil.ADMINISTRADOR,
        ativo=True
    ).exists()

    if not possui_permissao:
        raise ValidationError(
            "Você não tem permissão para gerenciar vínculos nesta instituição."
        )

    return administrador


def _obter_usuario_institucional(usuario_id):
    try:
        usuario = Usuario.objects.select_for_update().get(
            pk=usuario_id
        )
    except Usuario.DoesNotExist:
        raise ValidationError("Usuário não encontrado.")

    if not usuario.is_active:
        raise ValidationError("A conta do usuário está inativa.")

    if usuario.tipo_conta != Usuario.TipoConta.INSTITUCIONAL:
        raise ValidationError(
            "Somente contas institucionais podem receber vínculos."
        )

    if not usuario.pessoa_id:
        raise ValidationError(
            "A conta institucional precisa estar vinculada a uma pessoa."
        )

    return usuario


@transaction.atomic
def criar_vinculo_institucional(
    administrador,
    usuario_id,
    instituicao_id,
    perfil
):
    instituicao = _obter_instituicao(instituicao_id)

    _validar_administrador(administrador, instituicao)

    usuario = _obter_usuario_institucional(usuario_id)

    perfis_validos = [
        escolha[0]
        for escolha in VinculoInstituicao.Perfil.choices
    ]

    if perfil not in perfis_validos:
        raise ValidationError("Perfil institucional inválido.")

    try:
        with transaction.atomic():
            vinculo = VinculoInstituicao.objects.select_for_update().filter(
                usuario=usuario,
                instituicao=instituicao
            ).first()

            if vinculo:
                if vinculo.ativo:
                    raise ValidationError(
                        "Este usuário já possui vínculo ativo com a instituição."
                    )

                vinculo.perfil = perfil
                vinculo.ativo = True
                vinculo.full_clean()
                vinculo.save(
                    update_fields=[
                        "perfil",
                        "ativo",
                        "atualizado_em"
                    ]
                )

                return vinculo

            vinculo = VinculoInstituicao(
                usuario=usuario,
                instituicao=instituicao,
                perfil=perfil,
                ativo=True
            )

            vinculo.full_clean()
            vinculo.save()

            return vinculo

    except IntegrityError:
        raise ValidationError(
            "Não foi possível criar o vínculo. Verifique se ele já existe."
        )


@transaction.atomic
def desativar_vinculo_institucional(
    administrador,
    vinculo_id
):
    try:
        vinculo = VinculoInstituicao.objects.select_for_update().get(
            pk=vinculo_id
        )
    except VinculoInstituicao.DoesNotExist:
        raise ValidationError("Vínculo não encontrado.")

    instituicao = _obter_instituicao(
        vinculo.instituicao_id,
        exigir_ativa=False
    )

    _validar_administrador(administrador, instituicao)

    if not vinculo.ativo:
        raise ValidationError("Este vínculo já está inativo.")

    vinculo.ativo = False
    vinculo.save(update_fields=["ativo", "atualizado_em"])

    return vinculo


@transaction.atomic
def reativar_vinculo_institucional(
    administrador,
    vinculo_id
):
    try:
        vinculo = VinculoInstituicao.objects.select_for_update().get(
            pk=vinculo_id
        )
    except VinculoInstituicao.DoesNotExist:
        raise ValidationError("Vínculo não encontrado.")

    instituicao = _obter_instituicao(vinculo.instituicao_id)

    _validar_administrador(administrador, instituicao)

    if vinculo.ativo:
        raise ValidationError("Este vínculo já está ativo.")

    _obter_usuario_institucional(vinculo.usuario_id)

    vinculo.ativo = True
    vinculo.full_clean()
    vinculo.save(update_fields=["ativo", "atualizado_em"])

    return vinculo
