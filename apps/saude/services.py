from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone
from apps.alunos.models import Aluno, ResponsavelAluno
from apps.instituicoes.models import VinculoInstituicao
from apps.matriculas.models import Matricula

from .models import (
    FichaSaudeAluno,
    VersaoFichaSaude,
    DocumentoSaude,
    PermissaoAcessoSaude,
    HistoricoAcessoSaude,
)


Usuario = get_user_model()


def _usuario_ativo(usuario):
    if not usuario or not usuario.is_authenticated:
        raise PermissionDenied("Usuário não autenticado.")

    usuario_db = Usuario.objects.filter(
        pk=usuario.pk,
        is_active=True,
    ).first()

    if not usuario_db:
        raise PermissionDenied("Usuário inexistente ou inativo.")

    return usuario_db


def _instituicao_do_aluno(aluno):
    instituicao_id = (
        Matricula.objects.filter(
            aluno=aluno,
            situacao="ATIVA",
        )
        .values_list("instituicao_id", flat=True)
        .first()
    )

    if not instituicao_id:
        raise ValidationError(
            "O aluno não possui matrícula ativa em uma instituição."
        )

    return instituicao_id


def _exigir_administrador_institucional(usuario, instituicao_id):
    usuario = _usuario_ativo(usuario)

    if usuario.is_superuser:
        return usuario

    if getattr(usuario, "tipo_conta", None) != Usuario.TipoConta.INSTITUCIONAL:
        raise PermissionDenied(
            "Somente usuários institucionais podem executar esta operação."
        )

    autorizado = VinculoInstituicao.objects.filter(
        usuario=usuario,
        instituicao_id=instituicao_id,
        perfil=VinculoInstituicao.Perfil.ADMINISTRADOR,
        ativo=True,
        instituicao__ativa=True,
    ).exists()

    if not autorizado:
        raise PermissionDenied(
            "É necessário possuir vínculo ativo de administrador "
            "na instituição do aluno."
        )

    return usuario



def _validar_vinculo_responsavel(vinculo_id, usuario):
    usuario = _usuario_ativo(usuario)

    vinculo = (
        ResponsavelAluno.objects
        .select_related(
            "aluno",
            "responsavel",
            "responsavel__usuario",
        )
        .select_for_update()
        .filter(
            pk=vinculo_id,
            situacao="ATIVO",
            responsavel__ativo=True,
            responsavel__usuario=usuario,
            responsavel__usuario__is_active=True,
            aluno__ativo=True,
        )
        .first()
    )

    if not vinculo:
        raise PermissionDenied(
            "Não existe vínculo familiar ativo que permita esta operação."
        )

    return vinculo

def _exigir_permissao_saude(vinculo, codigo):
    agora = timezone.now()

    permissao = (
        PermissaoAcessoSaude.objects
        .filter(
            vinculo=vinculo,
            codigo=codigo,
        )
        .order_by("-criado_em", "-pk")
        .first()
    )

    if not permissao:
        raise PermissionDenied(
            "O responsável não possui permissão específica para esta operação."
        )

    if not permissao.concedida:
        raise PermissionDenied(
            "A permissão para esta operação foi revogada."
        )

    if permissao.inicio_vigencia > agora:
        raise PermissionDenied(
            "A permissão ainda não está vigente."
        )

    if permissao.fim_vigencia and permissao.fim_vigencia < agora:
        raise PermissionDenied(
            "A permissão para esta operação expirou."
        )


def _autorizar_administrador_para_aluno(usuario, aluno):
    """
    Autoriza o administrador global ou o administrador
    institucional da instituição à qual o aluno pertence.
    """
    usuario = _usuario_ativo(usuario)

    if usuario.is_superuser:
        return usuario

    instituicao_id = _instituicao_do_aluno(aluno)

    return _exigir_administrador_institucional(
        usuario,
        instituicao_id,
    )


def _validar_justificativa(justificativa, obrigatoria=False):
    if justificativa is None:
        justificativa = ""

    if not isinstance(justificativa, str):
        raise ValidationError(
            "A justificativa deve ser informada em formato de texto."
        )

    justificativa = justificativa.strip()

    if obrigatoria and not justificativa:
        raise ValidationError(
            "É obrigatório informar uma justificativa."
        )

    return justificativa


def _registrar_acesso(aluno, usuario, acao, detalhes=""):
    HistoricoAcessoSaude.objects.create(
        aluno=aluno,
        usuario=usuario,
        acao=acao,
        detalhes=detalhes,
    )



def _criar_versao(ficha, usuario, dados, origem):
    if not isinstance(dados, dict):
        raise ValidationError(
            "Os dados da atualização devem ser enviados em formato válido."
        )

    permitidos = {
        "tipo_sanguineo",
        "alergias",
        "restricoes_alimentares",
        "condicoes_relevantes",
        "medicamentos_continuos",
        "contato_emergencia",
        "observacoes",
    }

    campos_invalidos = set(dados.keys()) - permitidos

    if campos_invalidos:
        raise ValidationError(
            "Foram informados campos não permitidos na atualização."
        )

    ultima_versao = (
        VersaoFichaSaude.objects
        .filter(ficha=ficha)
        .order_by("-numero_versao")
        .values_list("numero_versao", flat=True)
        .first()
    )

    versao = VersaoFichaSaude(
        ficha=ficha,
        numero_versao=(ultima_versao or 0) + 1,
        origem_atualizacao=origem,
        situacao_validacao=VersaoFichaSaude.Situacao.PENDENTE,
        enviado_por=usuario,
        **dados,
    )

    versao.full_clean()
    versao.save()

    return versao


@transaction.atomic
def conceder_permissao_saude(
    vinculo_id,
    codigo,
    concedida,
    administrador,
    justificativa="",
):
    vinculo = (
        ResponsavelAluno.objects
        .select_related("aluno")
        .select_for_update()
        .filter(
            pk=vinculo_id,
            situacao="ATIVO",
            responsavel__ativo=True,
            aluno__ativo=True,
        )
        .first()
    )

    if not vinculo:
        raise ValidationError("Vínculo familiar não encontrado.")

    administrador = _autorizar_administrador_para_aluno(
        administrador,
        vinculo.aluno,
    )

    if codigo not in PermissaoAcessoSaude.Codigo.values:
        raise ValidationError("Código de permissão inválido.")

    if not isinstance(concedida, bool):
        raise ValidationError(
            "A situação da permissão deve ser informada como verdadeiro ou falso."
        )

    if justificativa is None:
        justificativa = ""

    if not isinstance(justificativa, str):
        raise ValidationError(
            "A justificativa deve ser informada em formato de texto."
        )

    justificativa = justificativa.strip()

    if not concedida and not justificativa:
        raise ValidationError(
            "É obrigatório informar uma justificativa para revogar a permissão."
        )

    permissao = PermissaoAcessoSaude(
        vinculo=vinculo,
        codigo=codigo,
        concedida=concedida,
        concedida_por=administrador,
        justificativa=justificativa,
    )

    permissao.full_clean()
    permissao.save()

    _registrar_acesso(
        vinculo.aluno,
        administrador,
        HistoricoAcessoSaude.Acao.ALTERACAO,
        "Permissão de saúde registrada.",
    )

    return permissao



@transaction.atomic
def enviar_atualizacao_responsavel(vinculo_id, usuario, dados):
    vinculo = _validar_vinculo_responsavel(vinculo_id, usuario)

    _exigir_permissao_saude(
        vinculo,
        PermissaoAcessoSaude.Codigo.ENVIAR_ATUALIZACAO,
    )

    # Serializa as operações de criação/atualização da ficha do aluno.
    aluno = Aluno.objects.select_for_update().get(
        pk=vinculo.aluno_id
    )

    ficha, _ = FichaSaudeAluno.objects.get_or_create(
        aluno=aluno,
    )

    ficha = FichaSaudeAluno.objects.select_for_update().get(
        pk=ficha.pk
    )

    if ficha.situacao != FichaSaudeAluno.Situacao.ATIVA:
        raise ValidationError("A ficha de saúde está arquivada.")

    usuario = _usuario_ativo(usuario)

    versao = _criar_versao(
        ficha=ficha,
        usuario=usuario,
        dados=dados,
        origem=VersaoFichaSaude.Origem.RESPONSAVEL,
    )

    _registrar_acesso(
        aluno,
        usuario,
        HistoricoAcessoSaude.Acao.ENVIO,
        "Atualização da ficha enviada para análise.",
    )

    return versao

@transaction.atomic
def aprovar_versao_saude(ficha_id, versao_id, administrador):
    ficha = (
        FichaSaudeAluno.objects
        .select_related("aluno")
        .select_for_update()
        .filter(pk=ficha_id)
        .first()
    )

    if not ficha:
        raise ValidationError("Ficha de saúde não encontrada.")

    administrador = _autorizar_administrador_para_aluno(
        administrador,
        ficha.aluno,
    )

    versao = (
        VersaoFichaSaude.objects
        .select_for_update()
        .filter(
            pk=versao_id,
            ficha=ficha,
            situacao_validacao=VersaoFichaSaude.Situacao.PENDENTE,
        )
        .first()
    )

    if not versao:
        raise ValidationError(
            "Versão pendente não encontrada nesta ficha."
        )

    versao.situacao_validacao = VersaoFichaSaude.Situacao.VALIDADA
    versao.validado_por = administrador
    versao.validado_em = timezone.now()

    versao.full_clean()
    versao.save()

    ficha.versao_atual = versao
    ficha.full_clean()
    ficha.save(update_fields=["versao_atual", "atualizada_em"])

    _registrar_acesso(
        ficha.aluno,
        administrador,
        HistoricoAcessoSaude.Acao.VALIDACAO,
        f"Versão {versao.numero_versao} aprovada.",
    )

    return versao


@transaction.atomic
def recusar_versao_saude(
    ficha_id,
    versao_id,
    administrador,
    justificativa,
):
    ficha = (
        FichaSaudeAluno.objects
        .select_related("aluno")
        .select_for_update()
        .filter(pk=ficha_id)
        .first()
    )

    if not ficha:
        raise ValidationError("Ficha de saúde não encontrada.")

    administrador = _autorizar_administrador_para_aluno(
        administrador,
        ficha.aluno,
    )

    versao = (
        VersaoFichaSaude.objects
        .select_for_update()
        .filter(
            pk=versao_id,
            ficha=ficha,
            situacao_validacao=VersaoFichaSaude.Situacao.PENDENTE,
        )
        .first()
    )

    if not versao:
        raise ValidationError(
            "Versão pendente não encontrada nesta ficha."
        )

    justificativa = _validar_justificativa(
        justificativa,
        obrigatoria=True,
    )

    versao.situacao_validacao = VersaoFichaSaude.Situacao.RECUSADA
    versao.validado_por = administrador
    versao.validado_em = timezone.now()
    versao.justificativa_recusa = justificativa

    versao.full_clean()
    versao.save()

    _registrar_acesso(
        ficha.aluno,
        administrador,
        HistoricoAcessoSaude.Acao.RECUSA,
        f"Versão {versao.numero_versao} recusada.",
    )

    return versao


@transaction.atomic
def enviar_documento_saude(
    vinculo_id,
    usuario,
    arquivo,
    categoria,
    descricao="",
    data_documento=None,
    validade=None,
    substitui_id=None,
):
    vinculo = _validar_vinculo_responsavel(vinculo_id, usuario)

    _exigir_permissao_saude(
        vinculo,
        PermissaoAcessoSaude.Codigo.ENVIAR_DOCUMENTO,
    )
    usuario = _usuario_ativo(usuario)

    documento = DocumentoSaude(
        aluno=vinculo.aluno,
        arquivo=arquivo,
        categoria=categoria,
        descricao=descricao,
        data_documento=data_documento,
        validade=validade,
        enviado_por=usuario,
        substitui_id=substitui_id,
    )

    try:
        documento.full_clean()
        documento.save()

        _registrar_acesso(
            aluno=vinculo.aluno,
            usuario=usuario,
            acao=HistoricoAcessoSaude.Acao.ENVIO,
            detalhes="Envio de documento de saúde.",
        )

        return documento

    finally:
        arquivo.close()

@transaction.atomic
def analisar_documento_saude(
    documento_id,
    administrador,
    aprovado,
    justificativa="",
):
    documento = (
        DocumentoSaude.objects
        .select_related("aluno")
        .select_for_update()
        .filter(pk=documento_id)
        .first()
    )

    if not documento:
        raise ValidationError("Documento de saúde não encontrado.")

    administrador = _autorizar_administrador_para_aluno(
        administrador,
        documento.aluno,
    )

    if not isinstance(aprovado, bool):
        raise ValidationError(
            "A decisão deve ser informada como verdadeiro ou falso."
        )

    justificativa = _validar_justificativa(
        justificativa,
        obrigatoria=not aprovado,
    )

    if documento.situacao != DocumentoSaude.Situacao.PENDENTE:
        raise ValidationError(
            "Somente documentos pendentes podem ser analisados."
        )

    documento.situacao = (
        DocumentoSaude.Situacao.APROVADO
        if aprovado
        else DocumentoSaude.Situacao.RECUSADO
    )

    documento.analisado_por = administrador
    documento.analisado_em = timezone.now()
    documento.justificativa_analise = justificativa

    documento.full_clean()
    documento.save()

    acao = (
        HistoricoAcessoSaude.Acao.VALIDACAO
        if aprovado
        else HistoricoAcessoSaude.Acao.RECUSA
    )

    _registrar_acesso(
        documento.aluno,
        administrador,
        acao,
        "Documento de saúde analisado.",
    )

    return documento

@transaction.atomic
def consultar_ficha_saude_responsavel(vinculo_id, usuario):
    vinculo = _validar_vinculo_responsavel(vinculo_id, usuario)

    _exigir_permissao_saude(
        vinculo,
        PermissaoAcessoSaude.Codigo.CONSULTAR_FICHA,
    )

    ficha = (
        FichaSaudeAluno.objects
        .select_related("versao_atual")
        .filter(
            aluno=vinculo.aluno,
            situacao=FichaSaudeAluno.Situacao.ATIVA,
        )
        .first()
    )

    _registrar_acesso(
        vinculo.aluno,
        usuario,
        HistoricoAcessoSaude.Acao.CONSULTA,
        "Consulta à ficha de saúde.",
    )

    return ficha

def _abrir_documento_saude_para_download(documento, usuario):
    """
    Abre um documento de saúde pelo storage privado e registra
    o acesso. Não gera nem utiliza URL pública.
    """
    if not documento.arquivo:
        raise ValidationError("O documento não possui um arquivo disponível.")

    try:
        documento.arquivo.open("rb")
    except (OSError, ValueError):
        raise ValidationError(
            "Não foi possível abrir o arquivo solicitado."
        )

    try:
        _registrar_acesso(
            aluno=documento.aluno,
            usuario=usuario,
            acao=HistoricoAcessoSaude.Acao.DOWNLOAD,
            detalhes="Download de documento de saúde.",
        )
    except Exception:
        documento.arquivo.close()
        raise

    return documento


@transaction.atomic
def baixar_documento_saude_responsavel(documento_id, vinculo_id, usuario):
    """
    Permite ao responsável baixar somente documentos aprovados
    do aluno ao qual possui vínculo e permissão de saúde vigente.
    """
    vinculo = _validar_vinculo_responsavel(vinculo_id, usuario)

    _exigir_permissao_saude(
        vinculo,
        PermissaoAcessoSaude.Codigo.CONSULTAR_DOCUMENTO,
    )

    usuario = _usuario_ativo(usuario)

    documento = (
        DocumentoSaude.objects
        .select_related("aluno")
        .select_for_update()
        .filter(
            pk=documento_id,
            aluno_id=vinculo.aluno_id,
        )
        .first()
    )

    if documento is None:
        raise ValidationError(
            "Documento de saúde não encontrado ou sem acesso."
        )

    if documento.situacao != DocumentoSaude.Situacao.APROVADO:
        raise PermissionDenied(
            "Este documento não está disponível para consulta."
        )

    return _abrir_documento_saude_para_download(documento, usuario)


@transaction.atomic
def baixar_documento_saude_administrador(documento_id, administrador):
    """
    Permite ao administrador global ou institucional autorizado
    baixar documentos de saúde para fins administrativos.
    """
    documento = (
        DocumentoSaude.objects
        .select_related("aluno")
        .select_for_update()
        .filter(pk=documento_id)
        .first()
    )

    if documento is None:
        raise ValidationError("Documento de saúde não encontrado.")

    administrador = _autorizar_administrador_para_aluno(
        administrador,
        documento.aluno,
    )

    return _abrir_documento_saude_para_download(
        documento,
        administrador,
    )