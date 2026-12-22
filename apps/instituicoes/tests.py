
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

from apps.pessoas.models import Pessoa

from .services import (
    criar_vinculo_institucional,
    desativar_vinculo_institucional,
    reativar_vinculo_institucional,
)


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
        pessoa = self.criar_pessoa()

        return Usuario.objects.create_user(
            email=email,
            password="senha-teste-123",
            pessoa=pessoa,
            tipo_conta=Usuario.TipoConta.INSTITUCIONAL
        )

    def criar_pessoa(self, cpf="52998224725"):
        return Pessoa.objects.create(
            nome_completo="Pessoa de Teste",
            cpf=cpf
        )

    def criar_usuario_institucional(self, email, cpf):
        pessoa = self.criar_pessoa(cpf=cpf)

        return Usuario.objects.create_user(
            email=email,
            password="senha-teste-123",
            pessoa=pessoa,
            tipo_conta=Usuario.TipoConta.INSTITUCIONAL
        )

    def criar_administrador_geral(self, email):
        return Usuario.objects.create_superuser(
            email=email,
            password="senha-teste-123"
        )

    def criar_administrador_institucional(
        self,
        email,
        cpf,
        instituicao
    ):
        usuario = self.criar_usuario_institucional(email, cpf)

        VinculoInstituicao.objects.create(
            usuario=usuario,
            instituicao=instituicao,
            perfil=VinculoInstituicao.Perfil.ADMINISTRADOR,
            ativo=True
        )

        return usuario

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

    def test_administrador_geral_pode_criar_vinculo(self):
        administrador = self.criar_administrador_geral(
            "admin@example.com"
        )

        usuario = self.criar_usuario_institucional(
            "colaborador@example.com",
            "52998224725"
        )

        instituicao = self.criar_instituicao(
            "Instituição A",
            "123456780001"
        )

        vinculo = criar_vinculo_institucional(
            administrador=administrador,
            usuario_id=usuario.id,
            instituicao_id=instituicao.id,
            perfil=VinculoInstituicao.Perfil.COLABORADOR
        )

        self.assertEqual(vinculo.usuario, usuario)
        self.assertEqual(vinculo.instituicao, instituicao)
        self.assertTrue(vinculo.ativo)

    def test_impedir_vinculo_para_conta_de_responsavel(self):
        administrador = self.criar_administrador_geral(
            "admin2@example.com"
        )

        pessoa = self.criar_pessoa("11144477735")

        responsavel = Usuario.objects.create_user(
            email="responsavel@example.com",
            password="senha-teste-123",
            pessoa=pessoa,
            tipo_conta=Usuario.TipoConta.RESPONSAVEL
        )

        instituicao = self.criar_instituicao(
            "Instituição B",
            "987654320001"
        )

        with self.assertRaises(ValidationError):
            criar_vinculo_institucional(
                administrador=administrador,
                usuario_id=responsavel.id,
                instituicao_id=instituicao.id,
                perfil=VinculoInstituicao.Perfil.COLABORADOR
            )

        self.assertFalse(
            VinculoInstituicao.objects.filter(
                usuario=responsavel,
                instituicao=instituicao
            ).exists()
        )

    def test_administrador_institucional_pode_criar_vinculo_na_propria_instituicao(self):
        instituicao = self.criar_instituicao(
            "Instituição C",
            "112223330001"
        )

        administrador = self.criar_administrador_institucional(
            "admin.institucional@example.com",
            "11144477735",
            instituicao
        )

        usuario = self.criar_usuario_institucional(
            "novo.colaborador@example.com",
            "12345678909"
        )

        vinculo = criar_vinculo_institucional(
            administrador=administrador,
            usuario_id=usuario.id,
            instituicao_id=instituicao.id,
            perfil=VinculoInstituicao.Perfil.COLABORADOR
        )

        self.assertEqual(vinculo.usuario, usuario)
        self.assertEqual(vinculo.instituicao, instituicao)
        self.assertTrue(vinculo.ativo)

    def test_administrador_institucional_nao_pode_gerenciar_outra_instituicao(self):
        instituicao_a = self.criar_instituicao(
            "Instituição D",
            "223334440001"
        )

        instituicao_b = self.criar_instituicao(
            "Instituição E",
            "334445550001"
        )

        administrador = self.criar_administrador_institucional(
            "admin.restrito@example.com",
            "98765432100",
            instituicao_a
        )

        usuario = self.criar_usuario_institucional(
            "colaborador.restrito@example.com",
            "11122233396"
        )

        with self.assertRaises(ValidationError):
            criar_vinculo_institucional(
                administrador=administrador,
                usuario_id=usuario.id,
                instituicao_id=instituicao_b.id,
                perfil=VinculoInstituicao.Perfil.COLABORADOR
            )

        self.assertFalse(
            VinculoInstituicao.objects.filter(
                usuario=usuario,
                instituicao=instituicao_b
            ).exists()
        )

    def test_colaborador_nao_pode_gerenciar_vinculos(self):
        instituicao = self.criar_instituicao(
            "Instituição F",
            "445556660001"
        )

        colaborador = self.criar_usuario_institucional(
            "colaborador.comum@example.com",
            "12312312387"
        )

        VinculoInstituicao.objects.create(
            usuario=colaborador,
            instituicao=instituicao,
            perfil=VinculoInstituicao.Perfil.COLABORADOR,
            ativo=True
        )

        usuario = self.criar_usuario_institucional(
            "novo.usuario@example.com",
            "32132132100"
        )

        with self.assertRaises(ValidationError):
            criar_vinculo_institucional(
                administrador=colaborador,
                usuario_id=usuario.id,
                instituicao_id=instituicao.id,
                perfil=VinculoInstituicao.Perfil.COLABORADOR
            )

        self.assertFalse(
            VinculoInstituicao.objects.filter(
                usuario=usuario,
                instituicao=instituicao
            ).exists()
        )

    def test_administrador_institucional_pode_desativar_vinculo(self):
        instituicao = self.criar_instituicao(
            "Instituição G",
            "556667770001"
        )

        administrador = self.criar_administrador_institucional(
            "admin.desativacao@example.com",
            "98765432100",
            instituicao
        )

        usuario = self.criar_usuario_institucional(
            "colaborador.desativacao@example.com",
            "11122233396"
        )

        vinculo = VinculoInstituicao.objects.create(
            usuario=usuario,
            instituicao=instituicao,
            perfil=VinculoInstituicao.Perfil.COLABORADOR,
            ativo=True
        )

        resultado = desativar_vinculo_institucional(
            administrador=administrador,
            vinculo_id=vinculo.id
        )

        resultado.refresh_from_db()

        self.assertFalse(resultado.ativo)

        self.assertTrue(
            VinculoInstituicao.objects.filter(
                pk=vinculo.pk
            ).exists()
        )

    def test_administrador_institucional_pode_reativar_vinculo(self):
        instituicao = self.criar_instituicao(
            "Instituição H",
            "667778880001"
        )

        administrador = self.criar_administrador_institucional(
            "admin.reativacao@example.com",
            "98765432100",
            instituicao
        )

        usuario = self.criar_usuario_institucional(
            "colaborador.reativacao@example.com",
            "11122233396"
        )

        vinculo = VinculoInstituicao.objects.create(
            usuario=usuario,
            instituicao=instituicao,
            perfil=VinculoInstituicao.Perfil.COLABORADOR,
            ativo=False
        )

        resultado = reativar_vinculo_institucional(
            administrador=administrador,
            vinculo_id=vinculo.id
        )

        resultado.refresh_from_db()

        self.assertTrue(resultado.ativo)

        self.assertEqual(
            VinculoInstituicao.objects.filter(
                pk=vinculo.pk
            ).count(),
            1
        )

    def test_colaborador_nao_pode_desativar_vinculo(self):
        instituicao = self.criar_instituicao(
            "Instituição I",
            "778889990001"
        )

        colaborador = self.criar_usuario_institucional(
            "colaborador.bloqueio@example.com",
            "12312312387"
        )

        VinculoInstituicao.objects.create(
            usuario=colaborador,
            instituicao=instituicao,
            perfil=VinculoInstituicao.Perfil.COLABORADOR,
            ativo=True
        )

        outro_usuario = self.criar_usuario_institucional(
            "outro.colaborador@example.com",
            "32132132100"
        )

        vinculo = VinculoInstituicao.objects.create(
            usuario=outro_usuario,
            instituicao=instituicao,
            perfil=VinculoInstituicao.Perfil.COLABORADOR,
            ativo=True
        )

        with self.assertRaises(ValidationError):
            desativar_vinculo_institucional(
                administrador=colaborador,
                vinculo_id=vinculo.id
            )

        vinculo.refresh_from_db()

        self.assertTrue(vinculo.ativo)

    def test_colaborador_nao_pode_reativar_vinculo(self):
        instituicao = self.criar_instituicao(
            "Instituição J",
            "889990000001"
        )

        colaborador = self.criar_usuario_institucional(
            "colaborador.reativacao.bloqueada@example.com",
            "12312312387"
        )

        VinculoInstituicao.objects.create(
            usuario=colaborador,
            instituicao=instituicao,
            perfil=VinculoInstituicao.Perfil.COLABORADOR,
            ativo=True
        )

        outro_usuario = self.criar_usuario_institucional(
            "outro.reativacao.bloqueada@example.com",
            "32132132100"
        )

        vinculo = VinculoInstituicao.objects.create(
            usuario=outro_usuario,
            instituicao=instituicao,
            perfil=VinculoInstituicao.Perfil.COLABORADOR,
            ativo=False
        )

        with self.assertRaises(ValidationError):
            reativar_vinculo_institucional(
                administrador=colaborador,
                vinculo_id=vinculo.id
            )

        vinculo.refresh_from_db()

        self.assertFalse(vinculo.ativo)

    def test_administrador_geral_pode_desativar_vinculo_de_instituicao_inativa(self):
        administrador = self.criar_administrador_geral(
            "admin.instituicao.inativa@example.com"
        )

        instituicao = self.criar_instituicao(
            "Instituição Inativa",
            "990001110001"
        )

        usuario = self.criar_usuario_institucional(
            "colaborador.instituicao.inativa@example.com",
            "12312312387"
        )

        vinculo = VinculoInstituicao.objects.create(
            usuario=usuario,
            instituicao=instituicao,
            perfil=VinculoInstituicao.Perfil.COLABORADOR,
            ativo=True
        )

        instituicao.ativa = False
        instituicao.save(update_fields=["ativa"])

        resultado = desativar_vinculo_institucional(
            administrador=administrador,
            vinculo_id=vinculo.id
        )

        resultado.refresh_from_db()

        self.assertFalse(resultado.ativo)

        self.assertTrue(
            VinculoInstituicao.objects.filter(
                pk=vinculo.pk
            ).exists()
        )

    def test_nao_pode_criar_vinculo_em_instituicao_inativa(self):
        administrador = self.criar_administrador_geral(
            "admin.criacao.inativa@example.com"
        )

        instituicao = self.criar_instituicao(
            "Instituição Inativa Criação",
            "990002220001"
        )

        usuario = self.criar_usuario_institucional(
            "colaborador.criacao.inativa@example.com",
            "12312312387"
        )

        instituicao.ativa = False
        instituicao.save(update_fields=["ativa"])

        with self.assertRaises(ValidationError):
            criar_vinculo_institucional(
                administrador=administrador,
                usuario_id=usuario.id,
                instituicao_id=instituicao.id,
                perfil=VinculoInstituicao.Perfil.COLABORADOR
            )

        self.assertFalse(
            VinculoInstituicao.objects.filter(
                usuario=usuario,
                instituicao=instituicao
            ).exists()
        )

    def test_nao_pode_reativar_vinculo_em_instituicao_inativa(self):
        administrador = self.criar_administrador_geral(
            "admin.reativacao.inativa@example.com"
        )

        instituicao = self.criar_instituicao(
            "Instituição Inativa Reativação",
            "990003330001"
        )

        usuario = self.criar_usuario_institucional(
            "colaborador.reativacao.inativa@example.com",
            "12312312387"
        )

        vinculo = VinculoInstituicao.objects.create(
            usuario=usuario,
            instituicao=instituicao,
            perfil=VinculoInstituicao.Perfil.COLABORADOR,
            ativo=False
        )

        instituicao.ativa = False
        instituicao.save(update_fields=["ativa"])

        with self.assertRaises(ValidationError):
            reativar_vinculo_institucional(
                administrador=administrador,
                vinculo_id=vinculo.id
            )

        vinculo.refresh_from_db()

        self.assertFalse(vinculo.ativo)
