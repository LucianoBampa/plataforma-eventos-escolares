
from django.test import TestCase
from django.core.exceptions import ValidationError

from .models import Pessoa
from .validators import (
    normalizar_cpf,
    validar_cpf,
)


class ValidacaoCPFTests(TestCase):

    def test_normalizar_cpf_remove_formatacao(self):
        resultado = normalizar_cpf("529.982.247-25")

        self.assertEqual(resultado, "52998224725")

    def test_validar_cpf_valido(self):
        self.assertIsNone(validar_cpf("52998224725"))

    def test_rejeitar_cpf_vazio(self):
        with self.assertRaises(ValidationError):
            validar_cpf("")

    def test_rejeitar_cpf_com_letras(self):
        with self.assertRaises(ValidationError):
            validar_cpf("5299822472A")

    def test_rejeitar_cpf_com_quantidade_incorreta(self):
        with self.assertRaises(ValidationError):
            validar_cpf("5299822472")

    def test_rejeitar_cpf_com_digitos_repetidos(self):
        with self.assertRaises(ValidationError):
            validar_cpf("11111111111")

    def test_rejeitar_cpf_com_digitos_verificadores_invalidos(self):
        with self.assertRaises(ValidationError):
            validar_cpf("52998224724")


class PessoaModelTests(TestCase):

    def test_normalizar_cpf_ao_salvar(self):
        pessoa = Pessoa.objects.create(
            nome_completo="Pessoa de Teste",
            cpf="529.982.247-25",
        )

        self.assertEqual(pessoa.cpf, "52998224725")

    def test_full_clean_valida_e_normaliza_cpf(self):
        pessoa = Pessoa(
            nome_completo="Pessoa de Teste",
            cpf="529.982.247-25",
        )

        pessoa.full_clean()

        self.assertEqual(pessoa.cpf, "52998224725")

    def test_full_clean_rejeita_cpf_invalido(self):
        pessoa = Pessoa(
            nome_completo="Pessoa de Teste",
            cpf="52998224724",
        )

        with self.assertRaises(ValidationError):
            pessoa.full_clean()

    def test_cpf_deve_ser_unico(self):
        Pessoa.objects.create(
            nome_completo="Primeira Pessoa",
            cpf="52998224725",
        )

        segunda_pessoa = Pessoa(
            nome_completo="Segunda Pessoa",
            cpf="529.982.247-25",
        )

        with self.assertRaises(ValidationError):
            segunda_pessoa.full_clean()
