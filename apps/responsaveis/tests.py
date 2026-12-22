
from django.db import IntegrityError, transaction
from datetime import date

from django.core.exceptions import ValidationError
from django.test import TestCase

from apps.pessoas.models import Pessoa
from apps.usuarios.models import Usuario
from apps.responsaveis.models import Responsavel

from apps.responsaveis.services import (
    cadastrar_responsavel,
    vincular_conta_responsavel,
)


class ResponsavelModelTests(TestCase):

    def setUp(self):
        self.pessoa = Pessoa.objects.create(
            nome_completo="Maria da Silva",
            cpf="529.982.247-25",
            data_nascimento=date(1985, 5, 10)
        )

        self.usuario = Usuario.objects.create_user(
            email="maria@email.com",
            password="SenhaTeste123",
            pessoa=self.pessoa,
            tipo_conta=Usuario.TipoConta.RESPONSAVEL
        )

    def test_criar_responsavel_com_conta_valida(self):
        responsavel = Responsavel(usuario=self.usuario)

        responsavel.full_clean()
        responsavel.save()

        self.assertTrue(responsavel.ativo)
        self.assertEqual(responsavel.usuario.pessoa, self.pessoa)

    def test_impedir_conta_institucional(self):
        self.usuario.tipo_conta = Usuario.TipoConta.INSTITUCIONAL
        self.usuario.save()

        responsavel = Responsavel(usuario=self.usuario)

        with self.assertRaises(ValidationError):
            responsavel.full_clean()

    def test_impedir_conta_sem_pessoa(self):
        self.usuario.pessoa = None
        self.usuario.save()

        responsavel = Responsavel(usuario=self.usuario)

        with self.assertRaises(ValidationError):
            responsavel.full_clean()

    def test_impedir_segundo_perfil_para_mesma_conta(self):
        Responsavel.objects.create(usuario=self.usuario)

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Responsavel.objects.create(usuario=self.usuario)


class ResponsavelServiceTests(TestCase):

    def test_cadastrar_responsavel_com_dados_validos(self):
        responsavel = cadastrar_responsavel(
            nome_completo="João da Silva",
            cpf="111.444.777-35",
            data_nascimento=date(1990, 5, 15),
            telefone_celular="17999999999",
            email="joao@email.com",
            senha="SenhaTeste123",
        )

        self.assertEqual(
            responsavel.usuario.pessoa.nome_completo,
            "João da Silva"
        )
        self.assertEqual(responsavel.usuario.email, "joao@email.com")
        self.assertTrue(
            responsavel.usuario.check_password("SenhaTeste123")
        )
        self.assertTrue(responsavel.ativo)
        self.assertEqual(Pessoa.objects.count(), 1)
        self.assertEqual(Usuario.objects.count(), 1)
        self.assertEqual(Responsavel.objects.count(), 1)

    def test_impedir_cadastro_com_cpf_duplicado(self):
        cadastrar_responsavel(
            nome_completo="Maria da Silva",
            cpf="52998224725",
            data_nascimento=date(1985, 5, 10),
            telefone_celular="17999999999",
            email="maria@email.com",
            senha="SenhaTeste123",
        )

        with self.assertRaises(ValidationError):
            cadastrar_responsavel(
                nome_completo="Outra Pessoa",
                cpf="52998224725",
                data_nascimento=date(1990, 1, 1),
                telefone_celular="17988888888",
                email="outra@email.com",
                senha="SenhaTeste123",
            )

    def test_impedir_cadastro_com_email_duplicado(self):
        cadastrar_responsavel(
            nome_completo="Maria da Silva",
            cpf="52998224725",
            data_nascimento=date(1985, 5, 10),
            telefone_celular="17999999999",
            email="maria@email.com",
            senha="SenhaTeste123",
        )

        with self.assertRaises(ValidationError):
            cadastrar_responsavel(
                nome_completo="João da Silva",
                cpf="11144477735",
                data_nascimento=date(1990, 5, 15),
                telefone_celular="17988888888",
                email="MARIA@email.com",
                senha="SenhaTeste123",
            )

    def test_impedir_cadastro_sem_nome(self):
        with self.assertRaises(ValidationError):
            cadastrar_responsavel(
                nome_completo="",
                cpf="11144477735",
                data_nascimento=date(1990, 5, 15),
                telefone_celular="17999999999",
                email="teste@email.com",
                senha="SenhaTeste123",
            )

    def test_impedir_cadastro_sem_data_nascimento(self):
        with self.assertRaises(ValidationError):
            cadastrar_responsavel(
                nome_completo="João da Silva",
                cpf="11144477735",
                data_nascimento=None,
                telefone_celular="17999999999",
                email="teste@email.com",
                senha="SenhaTeste123",
            )

    def test_impedir_cadastro_com_data_nascimento_texto(self):
        with self.assertRaises(ValidationError):
            cadastrar_responsavel(
                nome_completo="João da Silva",
                cpf="11144477735",
                data_nascimento="15/05/1990",
                telefone_celular="17999999999",
                email="teste@email.com",
                senha="SenhaTeste123",
            )

        self.assertEqual(Pessoa.objects.count(), 0)
        self.assertEqual(Usuario.objects.count(), 0)
        self.assertEqual(Responsavel.objects.count(), 0)

    def test_impedir_cadastro_sem_telefone(self):
        with self.assertRaises(ValidationError):
            cadastrar_responsavel(
                nome_completo="João da Silva",
                cpf="11144477735",
                data_nascimento=date(1990, 5, 15),
                telefone_celular="",
                email="teste@email.com",
                senha="SenhaTeste123",
            )

    def test_vincular_conta_responsavel_a_pessoa_existente(self):
        pessoa = Pessoa.objects.create(
            nome_completo="Carlos da Silva",
            cpf="52998224725",
            data_nascimento=date(1985, 5, 10),
            telefone_celular="17999999999",
        )

        conta_institucional = Usuario.objects.create_user(
            email="carlos.institucional@email.com",
            password="SenhaInstitucional123",
            pessoa=pessoa,
            tipo_conta=Usuario.TipoConta.INSTITUCIONAL,
        )

        administrador = Usuario.objects.create_superuser(
            email="admin_teste@email.com",
            password="SenhaAdmin123",
        )

        responsavel = vincular_conta_responsavel(
            pessoa_id=pessoa.id,
            email="carlos.responsavel@email.com",
            senha="SenhaResponsavel123",
            administrador=administrador,
        )

        pessoa.refresh_from_db()
        conta_institucional.refresh_from_db()

        self.assertEqual(responsavel.usuario.pessoa, pessoa)

        self.assertEqual(
            responsavel.usuario.tipo_conta,
            Usuario.TipoConta.RESPONSAVEL,
        )

        self.assertEqual(
            responsavel.usuario.email,
            "carlos.responsavel@email.com",
        )

        self.assertTrue(
            responsavel.usuario.check_password("SenhaResponsavel123")
        )

        self.assertEqual(conta_institucional.pessoa, pessoa)
        self.assertEqual(
            conta_institucional.tipo_conta,
            Usuario.TipoConta.INSTITUCIONAL,
        )

        self.assertEqual(Pessoa.objects.count(), 1)
        self.assertEqual(Usuario.objects.count(), 3)
        self.assertEqual(Responsavel.objects.count(), 1)

    def test_impedir_vinculacao_sem_administrador_geral(self):
        pessoa = Pessoa.objects.create(
            nome_completo="Carlos da Silva",
            cpf="52998224725",
            data_nascimento=date(1985, 5, 10),
            telefone_celular="17999999999",
        )

        usuario_comum = Usuario.objects.create_user(
            email="usuario@email.com",
            password="SenhaTeste123",
            pessoa=pessoa,
            tipo_conta=Usuario.TipoConta.INSTITUCIONAL,
        )

        with self.assertRaises(ValidationError):
            vincular_conta_responsavel(
                pessoa_id=pessoa.id,
                email="carlos.responsavel@email.com",
                senha="SenhaResponsavel123",
                administrador=usuario_comum,
            )

        self.assertEqual(Usuario.objects.count(), 1)
        self.assertEqual(Responsavel.objects.count(), 0)

    def test_impedir_vinculacao_por_administrador_inativo(self):
        pessoa = Pessoa.objects.create(
            nome_completo="Carlos da Silva",
            cpf="52998224725",
            data_nascimento=date(1985, 5, 10),
            telefone_celular="17999999999",
        )

        administrador = Usuario.objects.create_superuser(
            email="admin_inativo@email.com",
            password="SenhaAdmin123",
        )

        administrador.is_active = False
        administrador.save()

        with self.assertRaises(ValidationError):
            vincular_conta_responsavel(
                pessoa_id=pessoa.id,
                email="carlos.responsavel@email.com",
                senha="SenhaResponsavel123",
                administrador=administrador,
            )

        self.assertEqual(Usuario.objects.count(), 1)
        self.assertEqual(Responsavel.objects.count(), 0)

    def test_impedir_segunda_conta_responsavel_para_mesma_pessoa(self):
        pessoa = Pessoa.objects.create(
            nome_completo="Carlos da Silva",
            cpf="52998224725",
            data_nascimento=date(1985, 5, 10),
            telefone_celular="17999999999",
        )

        usuario_existente = Usuario.objects.create_user(
            email="carlos.responsavel@email.com",
            password="SenhaResponsavel123",
            pessoa=pessoa,
            tipo_conta=Usuario.TipoConta.RESPONSAVEL,
        )

        Responsavel.objects.create(usuario=usuario_existente)

        administrador = Usuario.objects.create_superuser(
            email="admin_teste@email.com",
            password="SenhaAdmin123",
        )

        with self.assertRaises(ValidationError):
            vincular_conta_responsavel(
                pessoa_id=pessoa.id,
                email="carlos.novo@email.com",
                senha="SenhaResponsavel456",
                administrador=administrador,
            )

        self.assertEqual(Usuario.objects.count(), 2)
        self.assertEqual(Responsavel.objects.count(), 1)

    def test_impedir_vinculacao_a_pessoa_inexistente(self):
        administrador = Usuario.objects.create_superuser(
            email="admin_teste@email.com",
            password="SenhaAdmin123",
        )

        with self.assertRaises(ValidationError):
            vincular_conta_responsavel(
                pessoa_id=99999,
                email="teste.responsavel@email.com",
                senha="SenhaResponsavel123",
                administrador=administrador,
            )

        self.assertEqual(Pessoa.objects.count(), 0)
        self.assertEqual(Usuario.objects.count(), 1)
        self.assertEqual(Responsavel.objects.count(), 0)

    def test_impedir_cadastro_com_email_none(self):
        with self.assertRaises(ValidationError):
            cadastrar_responsavel(
                nome_completo="João da Silva",
                cpf="11144477735",
                data_nascimento=date(1990, 5, 15),
                telefone_celular="17999999999",
                email=None,
                senha="SenhaTeste123",
            )

        self.assertEqual(Pessoa.objects.count(), 0)
        self.assertEqual(Usuario.objects.count(), 0)
        self.assertEqual(Responsavel.objects.count(), 0)

    def test_impedir_cadastro_com_nome_none(self):
        with self.assertRaises(ValidationError):
            cadastrar_responsavel(
                nome_completo=None,
                cpf="11144477735",
                data_nascimento=date(1990, 5, 15),
                telefone_celular="17999999999",
                email="teste@email.com",
                senha="SenhaTeste123",
            )

        self.assertEqual(Pessoa.objects.count(), 0)
        self.assertEqual(Usuario.objects.count(), 0)
        self.assertEqual(Responsavel.objects.count(), 0)

    def test_impedir_cadastro_com_telefone_none(self):
        with self.assertRaises(ValidationError):
            cadastrar_responsavel(
                nome_completo="João da Silva",
                cpf="11144477735",
                data_nascimento=date(1990, 5, 15),
                telefone_celular=None,
                email="teste@email.com",
                senha="SenhaTeste123",
            )

        self.assertEqual(Pessoa.objects.count(), 0)
        self.assertEqual(Usuario.objects.count(), 0)
        self.assertEqual(Responsavel.objects.count(), 0)

    def test_impedir_cadastro_com_senha_none(self):
        with self.assertRaises(ValidationError):
            cadastrar_responsavel(
                nome_completo="João da Silva",
                cpf="11144477735",
                data_nascimento=date(1990, 5, 15),
                telefone_celular="17999999999",
                email="teste@email.com",
                senha=None,
            )

        self.assertEqual(Pessoa.objects.count(), 0)
        self.assertEqual(Usuario.objects.count(), 0)
        self.assertEqual(Responsavel.objects.count(), 0)

    def test_impedir_cadastro_com_senha_numerica(self):
        with self.assertRaises(ValidationError):
            cadastrar_responsavel(
                nome_completo="João da Silva",
                cpf="11144477735",
                data_nascimento=date(1990, 5, 15),
                telefone_celular="17999999999",
                email="teste@email.com",
                senha=12345678,
            )

        self.assertEqual(Pessoa.objects.count(), 0)
        self.assertEqual(Usuario.objects.count(), 0)
        self.assertEqual(Responsavel.objects.count(), 0)

    def test_impedir_cadastro_com_senha_curta(self):
        with self.assertRaises(ValidationError):
            cadastrar_responsavel(
                nome_completo="João da Silva",
                cpf="11144477735",
                data_nascimento=date(1990, 5, 15),
                telefone_celular="17999999999",
                email="teste@email.com",
                senha="1234567",
            )

        self.assertEqual(Pessoa.objects.count(), 0)
        self.assertEqual(Usuario.objects.count(), 0)
        self.assertEqual(Responsavel.objects.count(), 0)

    def test_impedir_cadastro_com_email_invalido(self):
        with self.assertRaises(ValidationError):
            cadastrar_responsavel(
                nome_completo="João da Silva",
                cpf="11144477735",
                data_nascimento=date(1990, 5, 15),
                telefone_celular="17999999999",
                email="email-invalido",
                senha="SenhaTeste123",
            )

        self.assertEqual(Pessoa.objects.count(), 0)
        self.assertEqual(Usuario.objects.count(), 0)
        self.assertEqual(Responsavel.objects.count(), 0)

    def test_impedir_vinculacao_com_email_invalido(self):
        pessoa = Pessoa.objects.create(
            nome_completo="Carlos da Silva",
            cpf="52998224725",
            data_nascimento=date(1985, 5, 10),
            telefone_celular="17999999999",
        )

        administrador = Usuario.objects.create_superuser(
            email="admin_teste@email.com",
            password="SenhaAdmin123",
        )

        with self.assertRaises(ValidationError):
            vincular_conta_responsavel(
                pessoa_id=pessoa.id,
                email="email-invalido",
                senha="SenhaResponsavel123",
                administrador=administrador,
            )

        self.assertEqual(Pessoa.objects.count(), 1)
        self.assertEqual(Usuario.objects.count(), 1)
        self.assertEqual(Responsavel.objects.count(), 0)

    def test_normalizar_email_para_letras_minusculas(self):
        responsavel = cadastrar_responsavel(
            nome_completo="João da Silva",
            cpf="11144477735",
            data_nascimento=date(1990, 5, 15),
            telefone_celular="17999999999",
            email="JOAO@EMAIL.COM",
            senha="SenhaTeste123",
        )

        self.assertEqual(
            responsavel.usuario.email,
            "joao@email.com",
        )

    def test_normalizar_email_na_vinculacao_administrativa(self):
        pessoa = Pessoa.objects.create(
            nome_completo="Carlos da Silva",
            cpf="52998224725",
            data_nascimento=date(1985, 5, 10),
            telefone_celular="17999999999",
        )

        administrador = Usuario.objects.create_superuser(
            email="admin_teste@email.com",
            password="SenhaAdmin123",
        )

        responsavel = vincular_conta_responsavel(
            pessoa_id=pessoa.id,
            email="CARLOS@EMAIL.COM",
            senha="SenhaResponsavel123",
            administrador=administrador,
        )

        self.assertEqual(
            responsavel.usuario.email,
            "carlos@email.com",
        )

    def test_impedir_cadastro_com_senha_apenas_espacos(self):
        with self.assertRaises(ValidationError):
            cadastrar_responsavel(
                nome_completo="João da Silva",
                cpf="11144477735",
                data_nascimento=date(1990, 5, 15),
                telefone_celular="17999999999",
                email="teste@email.com",
                senha="        ",
            )

        self.assertEqual(Pessoa.objects.count(), 0)
        self.assertEqual(Usuario.objects.count(), 0)
        self.assertEqual(Responsavel.objects.count(), 0)

    def test_impedir_vinculacao_por_administrador_com_estado_desatualizado(self):
        pessoa = Pessoa.objects.create(
            nome_completo="Carlos da Silva",
            cpf="52998224725",
            data_nascimento=date(1985, 5, 10),
            telefone_celular="17999999999",
        )

        administrador = Usuario.objects.create_superuser(
            email="admin_desatualizado@email.com",
            password="SenhaAdmin123",
        )

        # Desativa o administrador diretamente no banco.
        # O objeto administrador continua com is_active=True em memória.
        Usuario.objects.filter(pk=administrador.pk).update(
            is_active=False
        )

        self.assertTrue(administrador.is_active)

        with self.assertRaises(ValidationError):
            vincular_conta_responsavel(
                pessoa_id=pessoa.id,
                email="carlos.responsavel@email.com",
                senha="SenhaResponsavel123",
                administrador=administrador,
            )

        self.assertEqual(Usuario.objects.count(), 1)
        self.assertEqual(Responsavel.objects.count(), 0)