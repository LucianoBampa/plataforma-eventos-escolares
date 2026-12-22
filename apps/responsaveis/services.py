
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.core.validators import validate_email

from apps.pessoas.models import Pessoa
from apps.pessoas.validators import normalizar_cpf, validar_cpf
from apps.usuarios.models import Usuario
from apps.responsaveis.models import Responsavel
from datetime import date


def _validar_texto_obrigatorio(valor, campo):
    if not isinstance(valor, str):
        raise ValidationError(f"O campo {campo} deve ser um texto.")

    valor = valor.strip()

    if not valor:
        raise ValidationError(f"O campo {campo} é obrigatório.")

    return valor

def _validar_senha(senha):
    if not isinstance(senha, str) or not senha.strip():
        raise ValidationError("A senha é obrigatória.")

    if len(senha) < 8:
        raise ValidationError(
            "A senha deve possuir pelo menos 8 caracteres."
        )

    return senha

def _criar_conta_responsavel(pessoa, email, senha):
    """
    Cria a conta e o perfil de responsável para uma Pessoa existente.
    Deve ser chamada dentro de uma transação.
    """

    email = _validar_texto_obrigatorio(email, "e-mail").lower()
    try:
        validate_email(email)
    except ValidationError as erro:
        raise ValidationError(
            "Informe um endereço de e-mail válido."
        ) from erro

    senha = _validar_senha(senha)

    if Usuario.objects.filter(email__iexact=email).exists():
        raise ValidationError(
            "Já existe uma conta cadastrada com este e-mail."
        )

    if Usuario.objects.filter(
        pessoa=pessoa,
        tipo_conta=Usuario.TipoConta.RESPONSAVEL
    ).exists():
        raise ValidationError(
            "Esta pessoa já possui uma conta de responsável."
        )

    usuario = Usuario(
        email=email,
        pessoa=pessoa,
        tipo_conta=Usuario.TipoConta.RESPONSAVEL,
    )

    usuario.set_password(senha)
    usuario.full_clean()
    usuario.save()

    responsavel = Responsavel(
        usuario=usuario,
        ativo=True,
    )

    responsavel.full_clean()
    responsavel.save()

    return responsavel


@transaction.atomic
def cadastrar_responsavel(
    nome_completo,
    cpf,
    data_nascimento,
    telefone_celular,
    email,
    senha,
):
    """
    Cria uma nova Pessoa, sua conta e seu perfil de responsável.
    """

    nome_completo = _validar_texto_obrigatorio(
        nome_completo,
        "nome completo"
    )

    cpf = _validar_texto_obrigatorio(cpf, "CPF")
    cpf = normalizar_cpf(cpf)
    validar_cpf(cpf)

    telefone_celular = _validar_texto_obrigatorio(
        telefone_celular,
        "telefone celular"
    )
    if not data_nascimento:
        raise ValidationError(
            "A data de nascimento é obrigatória."
        )

    if not isinstance(data_nascimento, date):
        raise ValidationError(
            "Informe uma data de nascimento válida."
        )

    if Pessoa.objects.filter(cpf=cpf).exists():
        raise ValidationError(
            "Já existe uma pessoa cadastrada com este CPF. "
            "O vínculo deve ser realizado pelo fluxo administrativo."
        )

    try:
        pessoa = Pessoa(
            nome_completo=nome_completo,
            cpf=cpf,
            data_nascimento=data_nascimento,
            telefone_celular=telefone_celular,
        )

        pessoa.full_clean()
        pessoa.save()

        return _criar_conta_responsavel(
            pessoa=pessoa,
            email=email,
            senha=senha,
        )

    except IntegrityError as erro:
        raise ValidationError(
            "Não foi possível concluir o cadastro. "
            "Verifique os dados informados."
        ) from erro


@transaction.atomic
def vincular_conta_responsavel(
    pessoa_id,
    email,
    senha,
    administrador,
):
    """
    Cria uma conta de responsável para uma Pessoa existente.

    A confirmação administrativa é obrigatória.
    """

    if (
        not isinstance(administrador, Usuario)
        or not administrador.is_authenticated
    ):
        raise ValidationError(
            "Somente um administrador geral autenticado "
            "pode realizar esta operação."
        )

    try:
        administrador = Usuario.objects.select_for_update().get(
            pk=administrador.pk
        )
    except Usuario.DoesNotExist:
        raise ValidationError(
            "Administrador não encontrado."
        )

    if not administrador.is_active or not administrador.is_superuser:
        raise ValidationError(
            "Somente um administrador geral ativo "
            "pode realizar esta operação."
        )

    try:
        pessoa = Pessoa.objects.select_for_update().get(
            pk=pessoa_id
        )

        return _criar_conta_responsavel(
            pessoa=pessoa,
            email=email,
            senha=senha,
        )

    except Pessoa.DoesNotExist as erro:
        raise ValidationError(
            "Pessoa não encontrada."
        ) from erro

    except IntegrityError as erro:
        raise ValidationError(
            "Não foi possível concluir a criação da conta."
        ) from erro
