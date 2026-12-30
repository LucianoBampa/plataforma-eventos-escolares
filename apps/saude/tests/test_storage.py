
import tempfile
from pathlib import Path

from django.core.files.base import ContentFile
from django.test import SimpleTestCase, override_settings

from apps.saude.storage import PrivateHealthStorage


class PrivateHealthStorageTests(SimpleTestCase):

    def setUp(self):
        self.diretorio_temporario = tempfile.TemporaryDirectory()

        self.configuracao = override_settings(
            PRIVATE_HEALTH_ROOT=Path(self.diretorio_temporario.name)
        )
        self.configuracao.enable()

        self.storage = PrivateHealthStorage()

    def tearDown(self):
        self.configuracao.disable()
        self.diretorio_temporario.cleanup()

    def test_utiliza_diretorio_privado(self):
        self.assertEqual(
            Path(self.storage.location),
            Path(self.diretorio_temporario.name),
        )

    def test_nao_disponibiliza_url_publica(self):
        with self.assertRaises(ValueError):
            self.storage.url("documento.pdf")

    def test_salva_e_le_arquivo(self):
        nome = self.storage.save(
            "documento.pdf",
            ContentFile(b"%PDF-1.7 teste"),
        )

        self.assertTrue(self.storage.exists(nome))

        with self.storage.open(nome, "rb") as arquivo:
            self.assertEqual(
                arquivo.read(),
                b"%PDF-1.7 teste",
            )

    def test_arquivo_fica_dentro_do_diretorio_privado(self):
        nome = self.storage.save(
            "documento.pdf",
            ContentFile(b"%PDF-1.7 teste"),
        )

        caminho = Path(self.storage.path(nome))

        self.assertEqual(
            caminho.parent,
            Path(self.diretorio_temporario.name),
        )
