
from io import BytesIO

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase

from apps.saude.validators import (
    validar_tamanho_documento_saude,
    validar_tipo_documento_saude,
)


class ValidarTamanhoDocumentoSaudeTests(SimpleTestCase):

    def test_aceita_arquivo_dentro_do_limite(self):
        arquivo = SimpleUploadedFile(
            "documento.pdf",
            b"%PDF-" + b"0" * 100,
        )

        validar_tamanho_documento_saude(arquivo)

    def test_rejeita_arquivo_acima_do_limite(self):
        arquivo = SimpleUploadedFile(
            "documento.pdf",
            b"%PDF-" + b"0" * (10 * 1024 * 1024),
        )

        with self.assertRaises(ValidationError):
            validar_tamanho_documento_saude(arquivo)


class ValidarTipoDocumentoSaudeTests(SimpleTestCase):

    def test_aceita_pdf(self):
        arquivo = SimpleUploadedFile(
            "documento.pdf",
            b"%PDF-1.7 conteudo",
        )

        validar_tipo_documento_saude(arquivo)

    def test_aceita_jpeg(self):
        arquivo = SimpleUploadedFile(
            "documento.jpg",
            b"\xff\xd8\xff" + b"conteudo",
        )

        validar_tipo_documento_saude(arquivo)

    def test_aceita_png(self):
        arquivo = SimpleUploadedFile(
            "documento.png",
            b"\x89PNG\r\n\x1a\n" + b"conteudo",
        )

        validar_tipo_documento_saude(arquivo)

    def test_rejeita_extensao_nao_permitida(self):
        arquivo = SimpleUploadedFile(
            "documento.exe",
            b"conteudo",
        )

        with self.assertRaises(ValidationError):
            validar_tipo_documento_saude(arquivo)

    def test_rejeita_conteudo_incompativel_com_extensao(self):
        arquivo = SimpleUploadedFile(
            "documento.pdf",
            b"conteudo falso",
        )

        with self.assertRaises(ValidationError):
            validar_tipo_documento_saude(arquivo)

    def test_preserva_posicao_original_do_arquivo(self):
        arquivo = BytesIO(b"%PDF-1.7 conteudo")
        arquivo.name = "documento.pdf"
        arquivo.seek(5)

        validar_tipo_documento_saude(arquivo)

        self.assertEqual(arquivo.tell(), 5)
