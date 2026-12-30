
from pathlib import Path

from django.core.exceptions import ValidationError


TAMANHO_MAXIMO_DOCUMENTO_SAUDE = 10 * 1024 * 1024

ASSINATURAS_PERMITIDAS = {
    ".pdf": b"%PDF-",
    ".jpg": b"\xff\xd8\xff",
    ".jpeg": b"\xff\xd8\xff",
    ".png": b"\x89PNG\r\n\x1a\n",
}


def validar_tamanho_documento_saude(arquivo):
    """
    Impede documentos de saúde maiores que 10 MB.
    """
    if arquivo.size > TAMANHO_MAXIMO_DOCUMENTO_SAUDE:
        raise ValidationError(
            "O arquivo não pode ultrapassar 10 MB."
        )


def validar_tipo_documento_saude(arquivo):
    """
    Confere a extensão e a assinatura real do arquivo.
    Não confia apenas no tipo informado pelo navegador.
    """
    extensao = Path(arquivo.name).suffix.lower()

    assinatura_esperada = ASSINATURAS_PERMITIDAS.get(extensao)

    if assinatura_esperada is None:
        raise ValidationError(
            "Formato não permitido. Envie PDF, JPG, JPEG ou PNG."
        )

    try:
        posicao_original = arquivo.tell()
        arquivo.seek(0)
        assinatura_real = arquivo.read(len(assinatura_esperada))
    except (AttributeError, OSError):
        raise ValidationError(
            "Não foi possível verificar o conteúdo do arquivo."
        )
    finally:
        try:
            arquivo.seek(posicao_original)
        except (AttributeError, OSError, UnboundLocalError):
            pass

    if assinatura_real != assinatura_esperada:
        raise ValidationError(
            "O conteúdo do arquivo não corresponde ao formato informado."
        )
