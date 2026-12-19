
from django.test import TestCase
from django.core.exceptions import ValidationError

from .validators import validar_cnpj, normalizar_cnpj
from .models import Instituicao


class CNPJValidatorTests(TestCase):

    def test_cnpj_numerico_valido(self):
        validar_cnpj("11.222.333/0001-81")

    def test_cnpj_alfanumerico_valido(self):
        validar_cnpj("12.ABC.345/01DE-35")

    def test_cnpj_com_pontuacao(self):
        resultado = normalizar_cnpj("11.222.333/0001-81")
        self.assertEqual(resultado, "11222333000181")

    def test_cnpj_com_letras_minusculas(self):
        resultado = normalizar_cnpj("12.abc.345/01de-35")
        self.assertEqual(resultado, "12ABC34501DE35")

    def test_cnpj_com_tamanho_invalido(self):
        with self.assertRaises(ValidationError):
            validar_cnpj("123456")

    def test_cnpj_com_digitos_invalidos(self):
        with self.assertRaises(ValidationError):
            validar_cnpj("11.222.333/0001-80")

    def test_cnpj_com_caracteres_repetidos(self):
        with self.assertRaises(ValidationError):
            validar_cnpj("11111111111111")

    def test_cnpj_com_letra_no_digito_verificador(self):
        with self.assertRaises(ValidationError):
            validar_cnpj("12ABC34501DE3A")


class InstituicaoModelTests(TestCase):

    def test_cnpj_normalizado_ao_salvar(self):
        instituicao = Instituicao(
            razao_social="Instituição de Teste Ltda",
            nome_fantasia="Instituição Teste",
            cnpj="11.222.333/0001-81",
            email="teste@example.com",
            telefone="17999999999",
            cep="14780000",
            logradouro="Rua de Teste",
            numero="100",
            bairro="Centro",
            cidade="Barretos",
            estado="SP",
        )

        instituicao.full_clean()
        instituicao.save()

        self.assertEqual(instituicao.cnpj, "11222333000181")
