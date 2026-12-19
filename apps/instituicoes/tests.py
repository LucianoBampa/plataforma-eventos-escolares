
from django.test import TestCase
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.contrib.auth import get_user_model

from .validators import (
    validar_cnpj,
    normalizar_cnpj,
    calcular_digito_verificador,
)
from .models import Instituicao, VinculoInstituicao


Usuario = get_user_model()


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


class VinculoInstituicaoTests(TestCase):

    def criar_instituicao(self, nome, base_cnpj):
        primeiro_digito = calcular_digito_verificador(base_cnpj)
        segundo_digito = calcular_digito_verificador(
            base_cnpj + primeiro_digito
        )

        cnpj = base_cnpj + primeiro_digito + segundo_digito

        return Instituicao.objects.create(
            razao_social=f"{nome} Ltda",
            nome_fantasia=nome,
            cnpj=cnpj,
            email="contato@example.com",
            telefone="17999999999",
            cep="14780000",
            logradouro="Rua de Teste",
            numero="100",
            bairro="Centro",
            cidade="Barretos",
            estado="SP",
        )

    def criar_usuario(self, email):
        return Usuario.objects.create_user(
            email=email,
            password="senha-teste-123"
        )

    def test_criar_vinculo_valido(self):
        usuario = self.criar_usuario("usuario1@example.com")
        instituicao = self.criar_instituicao(
            "Instituição A",
            "123456780001"
        )

        vinculo = VinculoInstituicao.objects.create(
            usuario=usuario,
            instituicao=instituicao,
        )

        self.assertEqual(vinculo.usuario, usuario)
        self.assertEqual(vinculo.instituicao, instituicao)
        self.assertEqual(
            vinculo.perfil,
            VinculoInstituicao.Perfil.COLABORADOR
        )
        self.assertTrue(vinculo.ativo)

    def test_usuario_pode_ter_vinculos_em_instituicoes_diferentes(self):
        usuario = self.criar_usuario("usuario2@example.com")

        instituicao_a = self.criar_instituicao(
            "Instituição A",
            "123456780001"
        )

        instituicao_b = self.criar_instituicao(
            "Instituição B",
            "987654320001"
        )

        VinculoInstituicao.objects.create(
            usuario=usuario,
            instituicao=instituicao_a,
        )

        VinculoInstituicao.objects.create(
            usuario=usuario,
            instituicao=instituicao_b,
        )

        quantidade = VinculoInstituicao.objects.filter(
            usuario=usuario
        ).count()

        self.assertEqual(quantidade, 2)

    def test_impedir_vinculo_duplicado(self):
        usuario = self.criar_usuario("usuario3@example.com")
        instituicao = self.criar_instituicao(
            "Instituição A",
            "123456780001"
        )

        VinculoInstituicao.objects.create(
            usuario=usuario,
            instituicao=instituicao,
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                VinculoInstituicao.objects.create(
                    usuario=usuario,
                    instituicao=instituicao,
                )

    def test_desativar_vinculo_sem_excluir_registro(self):
        usuario = self.criar_usuario("usuario4@example.com")
        instituicao = self.criar_instituicao(
            "Instituição A",
            "123456780001"
        )

        vinculo = VinculoInstituicao.objects.create(
            usuario=usuario,
            instituicao=instituicao,
        )

        vinculo.ativo = False
        vinculo.save(update_fields=["ativo"])

        vinculo_atualizado = VinculoInstituicao.objects.get(
            pk=vinculo.pk
        )

        self.assertFalse(vinculo_atualizado.ativo)
        self.assertEqual(
            VinculoInstituicao.objects.filter(pk=vinculo.pk).count(),
            1
        )
