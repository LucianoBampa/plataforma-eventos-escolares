
from datetime import date

from django.test import TestCase
from django.urls import reverse

from apps.pessoas.models import Pessoa
from apps.usuarios.models import Usuario
from apps.instituicoes.models import Instituicao, VinculoInstituicao
from apps.instituicoes.tests import calcular_digito_verificador
from apps.responsaveis.services import cadastrar_responsavel


class UsuarioViewsTests(TestCase):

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

    def criar_usuario_institucional(self, email, cpf):
        pessoa = Pessoa.objects.create(
            nome_completo="Colaborador de Teste",
            cpf=cpf,
        )

        return Usuario.objects.create_user(
            email=email,
            password="senha-teste-123",
            pessoa=pessoa,
            tipo_conta=Usuario.TipoConta.INSTITUCIONAL,
        )

    def criar_vinculo(self, usuario, instituicao):
        return VinculoInstituicao.objects.create(
            usuario=usuario,
            instituicao=instituicao,
            perfil=VinculoInstituicao.Perfil.COLABORADOR,
            ativo=True,
        )

    def criar_responsavel(self):
        return cadastrar_responsavel(
            nome_completo="Responsável de Teste",
            cpf="52998224725",
            data_nascimento=date(1990, 5, 15),
            telefone_celular="17999999999",
            email="responsavel@example.com",
            senha="senha-teste-123",
        )

    def test_usuario_anonimo_deve_fazer_login(self):
        resposta = self.client.get(
            reverse("selecionar_instituicao")
        )

        self.assertEqual(resposta.status_code, 302)
        self.assertIn("/usuarios/login/", resposta.url)

    def test_conta_responsavel_nao_pode_selecionar_instituicao(self):
        responsavel = self.criar_responsavel()
        self.client.force_login(responsavel.usuario)

        resposta = self.client.get(
            reverse("selecionar_instituicao")
        )

        self.assertRedirects(
            resposta,
            reverse("login"),
            fetch_redirect_response=False,
        )

    def test_conta_responsavel_nao_pode_acessar_inicio_institucional(self):
        responsavel = self.criar_responsavel()
        self.client.force_login(responsavel.usuario)

        resposta = self.client.get(
            reverse("inicio_institucional")
        )

        self.assertRedirects(
            resposta,
            reverse("login"),
            fetch_redirect_response=False,
        )

    def test_usuario_com_um_vinculo_e_redirecionado_ao_inicio(self):
        usuario = self.criar_usuario_institucional(
            "colaborador1@example.com",
            "52998224725",
        )

        instituicao = self.criar_instituicao(
            "Instituição A",
            "123456780001",
        )

        self.criar_vinculo(usuario, instituicao)
        self.client.force_login(usuario)

        resposta = self.client.get(
            reverse("selecionar_instituicao")
        )

        self.assertRedirects(
            resposta,
            reverse("inicio_institucional"),
        )

        self.assertEqual(
            int(self.client.session["instituicao_id"]),
            instituicao.id,
        )

    def test_usuario_com_varios_vinculos_pode_escolher_instituicao(self):
        usuario = self.criar_usuario_institucional(
            "colaborador2@example.com",
            "11144477735",
        )

        instituicao_a = self.criar_instituicao(
            "Instituição B",
            "987654320001",
        )

        instituicao_b = self.criar_instituicao(
            "Instituição C",
            "112223330001",
        )

        self.criar_vinculo(usuario, instituicao_a)
        self.criar_vinculo(usuario, instituicao_b)

        self.client.force_login(usuario)

        resposta = self.client.get(
            reverse("selecionar_instituicao")
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertTemplateUsed(
            resposta,
            "registration/selecionar_instituicao.html",
        )

        resposta = self.client.post(
            reverse("selecionar_instituicao"),
            {"vinculo": self.usuario_vinculo_id(
                usuario, instituicao_b
            )},
        )

        self.assertRedirects(
            resposta,
            reverse("inicio_institucional"),
        )

        self.assertEqual(
            int(self.client.session["instituicao_id"]),
            instituicao_b.id,
        )

    def usuario_vinculo_id(self, usuario, instituicao):
        return VinculoInstituicao.objects.get(
            usuario=usuario,
            instituicao=instituicao,
        ).id

    def test_inicio_exibe_instituicao_selecionada(self):
        usuario = self.criar_usuario_institucional(
            "colaborador3@example.com",
            "12345678909",
        )

        instituicao = self.criar_instituicao(
            "Instituição D",
            "223334440001",
        )

        self.criar_vinculo(usuario, instituicao)
        self.client.force_login(usuario)

        sessao = self.client.session
        sessao["instituicao_id"] = instituicao.id
        sessao.save()

        resposta = self.client.get(
            reverse("inicio_institucional")
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertTemplateUsed(
            resposta,
            "institucional/inicio.html",
        )
        self.assertEqual(
            resposta.context["instituicao"],
            instituicao,
        )

    def test_inicio_rejeita_vinculo_desativado(self):
        usuario = self.criar_usuario_institucional(
            "colaborador4@example.com",
            "11122233396",
        )

        instituicao = self.criar_instituicao(
            "Instituição E",
            "334445550001",
        )

        vinculo = self.criar_vinculo(usuario, instituicao)
        self.client.force_login(usuario)

        sessao = self.client.session
        sessao["instituicao_id"] = instituicao.id
        sessao.save()

        vinculo.ativo = False
        vinculo.save(update_fields=["ativo"])

        resposta = self.client.get(
            reverse("inicio_institucional")
        )

        self.assertRedirects(
            resposta,
            reverse("selecionar_instituicao"),
        )

        self.assertNotIn(
            "instituicao_id",
            self.client.session,
        )

    def test_inicio_rejeita_instituicao_desativada(self):
        usuario = self.criar_usuario_institucional(
            "colaborador5@example.com",
            "32165498700",
        )

        instituicao = self.criar_instituicao(
            "Instituição F",
            "445556660001",
        )

        self.criar_vinculo(usuario, instituicao)
        self.client.force_login(usuario)

        sessao = self.client.session
        sessao["instituicao_id"] = instituicao.id
        sessao.save()

        instituicao.ativa = False
        instituicao.save(update_fields=["ativa"])

        resposta = self.client.get(
            reverse("inicio_institucional")
        )

        self.assertRedirects(
            resposta,
            reverse("selecionar_instituicao"),
        )

        self.assertNotIn(
            "instituicao_id",
            self.client.session,
        )

    def test_sem_vinculo_limpa_instituicao_da_sessao(self):
        usuario = self.criar_usuario_institucional(
            "colaborador6@example.com",
            "98765432100",
        )

        self.client.force_login(usuario)

        sessao = self.client.session
        sessao["instituicao_id"] = 999
        sessao.save()

        resposta = self.client.get(
            reverse("selecionar_instituicao")
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertTemplateUsed(
            resposta,
            "registration/sem_instituicao.html",
        )

        self.assertNotIn(
            "instituicao_id",
            self.client.session,
        )

    def test_inicio_sem_contexto_redireciona_para_selecao(self):
        usuario = self.criar_usuario_institucional(
            "colaborador7@example.com",
            "12312312387",
        )

        self.client.force_login(usuario)

        resposta = self.client.get(
            reverse("inicio_institucional")
        )

        self.assertRedirects(
            resposta,
            reverse("selecionar_instituicao"),
        )

    def test_login_superusuario_redireciona_para_admin(self):
        usuario = Usuario.objects.create_superuser(
            email="admin@example.com",
            password="senha-admin-123",
        )

        resposta = self.client.post(
            reverse("login"),
            {
                "username": usuario.email,
                "password": "senha-admin-123",
            },
        )

        self.assertRedirects(
            resposta,
            reverse("admin:index"),
            fetch_redirect_response=False,
        )

    def test_login_institucional_redireciona_para_selecao(self):
        usuario = self.criar_usuario_institucional(
            "login.institucional@example.com",
            "52998224725",
        )

        resposta = self.client.post(
            reverse("login"),
            {
                "username": usuario.email,
                "password": "senha-teste-123",
            },
        )

        self.assertRedirects(
            resposta,
            reverse("selecionar_instituicao"),
            fetch_redirect_response=False,
        )

    def test_login_responsavel_redireciona_para_inicio(self):
        responsavel = self.criar_responsavel()

        resposta = self.client.post(
            reverse("login"),
            {
                "username": responsavel.usuario.email,
                "password": "senha-teste-123",
            },
        )

        self.assertRedirects(
            resposta,
            reverse("inicio_responsavel"),
            fetch_redirect_response=False,
        )

    def test_conta_institucional_nao_pode_acessar_inicio_responsavel(self):
        usuario = self.criar_usuario_institucional(
            "acesso.institucional@example.com",
            "11144477735",
        )

        self.client.force_login(usuario)

        resposta = self.client.get(
            reverse("inicio_responsavel")
        )

        self.assertRedirects(
            resposta,
            reverse("login"),
            fetch_redirect_response=False,
        )

    def test_responsavel_acessa_inicio_com_cadastro_ativo(self):
        responsavel = self.criar_responsavel()

        self.client.force_login(responsavel.usuario)

        resposta = self.client.get(
            reverse("inicio_responsavel")
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertTemplateUsed(
            resposta,
            "responsavel/inicio.html",
        )
        self.assertEqual(
            resposta.context["responsavel"],
            responsavel,
        )

    def test_responsavel_com_cadastro_inativo_nao_acessa_inicio(self):
        responsavel = self.criar_responsavel()
        responsavel.ativo = False
        responsavel.save(update_fields=["ativo"])

        self.client.force_login(responsavel.usuario)

        resposta = self.client.get(
            reverse("inicio_responsavel")
        )

        self.assertRedirects(
            resposta,
            reverse("login"),
            fetch_redirect_response=False,
        )

class UsuarioManagerTests(TestCase):

    def test_criar_usuario_institucional_com_pessoa(self):
        pessoa = Pessoa.objects.create(
            nome_completo="Colaborador Teste",
            cpf="52998224725",
        )

        usuario = Usuario.objects.create_user(
            email="colaborador@example.com",
            password="SenhaTeste123",
            pessoa=pessoa,
            tipo_conta=Usuario.TipoConta.INSTITUCIONAL,
        )

        self.assertEqual(usuario.pessoa, pessoa)
        self.assertEqual(
            usuario.tipo_conta,
            Usuario.TipoConta.INSTITUCIONAL,
        )
        self.assertTrue(usuario.check_password("SenhaTeste123"))
        self.assertFalse(usuario.is_staff)
        self.assertFalse(usuario.is_superuser)

    def test_criar_usuario_responsavel_com_pessoa(self):
        pessoa = Pessoa.objects.create(
            nome_completo="Responsável Teste",
            cpf="11144477735",
        )

        usuario = Usuario.objects.create_user(
            email="responsavel@example.com",
            password="SenhaTeste123",
            pessoa=pessoa,
            tipo_conta=Usuario.TipoConta.RESPONSAVEL,
        )

        self.assertEqual(usuario.pessoa, pessoa)
        self.assertEqual(
            usuario.tipo_conta,
            Usuario.TipoConta.RESPONSAVEL,
        )

    def test_criar_superusuario_sem_pessoa(self):
        usuario = Usuario.objects.create_superuser(
            email="admin@example.com",
            password="SenhaAdmin123",
        )

        self.assertIsNone(usuario.pessoa)
        self.assertIsNone(usuario.tipo_conta)
        self.assertTrue(usuario.is_staff)
        self.assertTrue(usuario.is_superuser)
        self.assertTrue(usuario.is_active)

    def test_impedir_superusuario_sem_is_staff(self):
        with self.assertRaises(ValueError):
            Usuario.objects.create_superuser(
                email="admin@example.com",
                password="SenhaAdmin123",
                is_staff=False,
            )

    def test_impedir_superusuario_sem_is_superuser(self):
        with self.assertRaises(ValueError):
            Usuario.objects.create_superuser(
                email="admin@example.com",
                password="SenhaAdmin123",
                is_superuser=False,
            )

    def test_impedir_usuario_comum_sem_pessoa(self):
        with self.assertRaises(ValueError):
            Usuario.objects.create_user(
                email="sem.pessoa@example.com",
                password="SenhaTeste123",
                tipo_conta=Usuario.TipoConta.INSTITUCIONAL,
            )

    def test_impedir_usuario_comum_sem_tipo_conta(self):
        pessoa = Pessoa.objects.create(
            nome_completo="Pessoa Sem Tipo",
            cpf="93541134780",
        )

        with self.assertRaises(ValueError):
            Usuario.objects.create_user(
                email="sem.tipo@example.com",
                password="SenhaTeste123",
                pessoa=pessoa,
            )

    def test_impedir_tipo_conta_invalido(self):
        pessoa = Pessoa.objects.create(
            nome_completo="Pessoa Tipo Invalido",
            cpf="11144477735",
        )

        with self.assertRaises(ValueError):
            Usuario.objects.create_user(
                email="tipo.invalido@example.com",
                password="SenhaTeste123",
                pessoa=pessoa,
                tipo_conta="INVALIDO",
            )

    def test_impedir_usuario_comum_com_is_staff(self):
        pessoa = Pessoa.objects.create(
            nome_completo="Pessoa Staff",
            cpf="52998224725",
        )

        with self.assertRaises(ValueError):
            Usuario.objects.create_user(
                email="staff@example.com",
                password="SenhaTeste123",
                pessoa=pessoa,
                tipo_conta=Usuario.TipoConta.INSTITUCIONAL,
                is_staff=True,
            )