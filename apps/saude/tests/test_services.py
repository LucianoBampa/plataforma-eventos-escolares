
from datetime import date

from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.files.storage import InMemoryStorage
from django.test import TestCase

from apps.alunos.models import Aluno
from apps.alunos.services import (
    criar_aluno,
    criar_vinculo_responsavel_aluno,
)
from apps.instituicoes.models import Instituicao, VinculoInstituicao
from apps.instituicoes.validators import calcular_digito_verificador
from apps.matriculas.services import criar_matricula
from apps.pessoas.models import Pessoa
from apps.responsaveis.models import Responsavel
from apps.responsaveis.services import cadastrar_responsavel
from apps.usuarios.models import Usuario

from apps.saude.models import (
    FichaSaudeAluno,
    VersaoFichaSaude,
    DocumentoSaude,
    PermissaoAcessoSaude,
    HistoricoAcessoSaude,
)
from apps.saude.services import (
    conceder_permissao_saude,
    enviar_atualizacao_responsavel,
    aprovar_versao_saude,
    recusar_versao_saude,
    enviar_documento_saude,
    analisar_documento_saude,
    consultar_ficha_saude_responsavel,
    baixar_documento_saude_responsavel,
    baixar_documento_saude_administrador,
)



class SaudeServicesTests(TestCase):

    def setUp(self):
        self.admin = Usuario.objects.create_superuser(
            email="admin.saude@example.com",
            password="SenhaAdmin123",
        )

        self.pessoa_aluno = Pessoa.objects.create(
            nome_completo="Aluno de Saúde",
            cpf="52998224725",
        )

        self.aluno = criar_aluno(
            self.pessoa_aluno.pk,
            self.admin,
        )

        self.instituicao = self.criar_instituicao()

        criar_matricula(
            aluno_id=self.aluno.pk,
            instituicao_id=self.instituicao.pk,
            codigo="MAT-SAUDE-001",
            administrador=self.admin,
        )

        cadastrar_responsavel(
            nome_completo="Responsável de Teste",
            cpf="11144477735",
            data_nascimento=date(1990, 5, 10),
            telefone_celular="17999999999",
            email="responsavel.saude@example.com",
            senha="SenhaResponsavel123",
        )

        self.responsavel = Responsavel.objects.get(
            usuario__email="responsavel.saude@example.com"
        )

        self.usuario_responsavel = self.responsavel.usuario

        self.vinculo = criar_vinculo_responsavel_aluno(
            responsavel_id=self.responsavel.pk,
            aluno_id=self.aluno.pk,
            administrador=self.admin,
            parentesco="Responsável",
            responsabilidade_legal=True,
        )

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        campo_arquivo = DocumentoSaude._meta.get_field("arquivo")

        cls.storage_original = campo_arquivo.storage
        campo_arquivo.storage = InMemoryStorage()


    @classmethod
    def tearDownClass(cls):
        campo_arquivo = DocumentoSaude._meta.get_field("arquivo")

        campo_arquivo.storage = cls.storage_original

        super().tearDownClass()

    def tearDown(self):
        arquivo_upload = getattr(self, "arquivo_upload", None)

        if arquivo_upload:
            arquivo_upload.close()

        documento_teste = getattr(self, "documento_teste", None)

        if documento_teste and documento_teste.arquivo:
            documento_teste.arquivo.close()

        super().tearDown()

    def criar_instituicao(self):
        base_cnpj = "123456780001"

        primeiro_digito = calcular_digito_verificador(base_cnpj)
        segundo_digito = calcular_digito_verificador(
            base_cnpj + primeiro_digito
        )

        return Instituicao.objects.create(
            razao_social="Instituição de Teste Ltda",
            nome_fantasia="Instituição de Teste",
            cnpj=base_cnpj + primeiro_digito + segundo_digito,
            email="instituicao.saude@example.com",
            telefone="17999999999",
            cep="14780000",
            logradouro="Rua de Teste",
            numero="100",
            bairro="Centro",
            cidade="Barretos",
            estado="SP",
        )

    def conceder_permissao(self, codigo):
        return conceder_permissao_saude(
            vinculo_id=self.vinculo.pk,
            codigo=codigo,
            concedida=True,
            administrador=self.admin,
        )

    def criar_documento_teste(self, aprovado=False):
        self.conceder_permissao(
            PermissaoAcessoSaude.Codigo.ENVIAR_DOCUMENTO
        )

        arquivo = SimpleUploadedFile(
            "atestado.pdf",
            b"%PDF-1.4\nArquivo de teste para download",
            content_type="application/pdf",
        )

        self.arquivo_upload = arquivo

        documento = enviar_documento_saude(
            vinculo_id=self.vinculo.pk,
            usuario=self.usuario_responsavel,
            arquivo=arquivo,
            categoria=DocumentoSaude.Categoria.ATESTADO,
            descricao="Documento para teste de download",
        )

        self.documento_teste = documento

        if aprovado:
            analisar_documento_saude(
                documento_id=documento.pk,
                administrador=self.admin,
                aprovado=True,
            )
            documento.refresh_from_db()

        return documento

    def criar_usuario_institucional(self, email, perfil):
        pessoa = Pessoa.objects.create(
            nome_completo=f"Usuário {email}",
            cpf="12345678909",
        )

        usuario = Usuario.objects.create_user(
            email=email,
            password="SenhaInstitucional123",
            pessoa=pessoa,
            tipo_conta=Usuario.TipoConta.INSTITUCIONAL,
        )

        VinculoInstituicao.objects.create(
            usuario=usuario,
            instituicao=self.instituicao,
            perfil=perfil,
            ativo=True,
        )

        return usuario

    def test_impedir_atualizacao_sem_permissao(self):
        with self.assertRaises(PermissionDenied):
            enviar_atualizacao_responsavel(
                vinculo_id=self.vinculo.pk,
                usuario=self.usuario_responsavel,
                dados={"alergias": "Informação de teste"},
            )

        self.assertFalse(FichaSaudeAluno.objects.exists())
        self.assertFalse(VersaoFichaSaude.objects.exists())

    def test_enviar_atualizacao_cria_versao_pendente(self):
        self.conceder_permissao(
            PermissaoAcessoSaude.Codigo.ENVIAR_ATUALIZACAO
        )

        versao = enviar_atualizacao_responsavel(
            vinculo_id=self.vinculo.pk,
            usuario=self.usuario_responsavel,
            dados={"alergias": "Informação de teste"},
        )

        ficha = FichaSaudeAluno.objects.get(aluno=self.aluno)

        self.assertEqual(versao.ficha, ficha)
        self.assertEqual(versao.numero_versao, 1)
        self.assertEqual(
            versao.situacao_validacao,
            VersaoFichaSaude.Situacao.PENDENTE,
        )
        self.assertIsNone(ficha.versao_atual)

    def test_aprovar_versao_atualiza_ficha(self):
        self.conceder_permissao(
            PermissaoAcessoSaude.Codigo.ENVIAR_ATUALIZACAO
        )

        versao = enviar_atualizacao_responsavel(
            self.vinculo.pk,
            self.usuario_responsavel,
            {"alergias": "Informação aprovada"},
        )

        aprovar_versao_saude(
            ficha_id=versao.ficha_id,
            versao_id=versao.pk,
            administrador=self.admin,
        )

        versao.refresh_from_db()
        ficha = FichaSaudeAluno.objects.get(aluno=self.aluno)

        self.assertEqual(
            versao.situacao_validacao,
            VersaoFichaSaude.Situacao.VALIDADA,
        )
        self.assertEqual(ficha.versao_atual, versao)
        self.assertEqual(versao.validado_por, self.admin)
        self.assertIsNotNone(versao.validado_em)

    def test_recusar_versao_nao_altera_versao_atual(self):
        self.conceder_permissao(
            PermissaoAcessoSaude.Codigo.ENVIAR_ATUALIZACAO
        )

        primeira = enviar_atualizacao_responsavel(
            self.vinculo.pk,
            self.usuario_responsavel,
            {"alergias": "Primeira informação"},
        )

        aprovar_versao_saude(
            primeira.ficha_id,
            primeira.pk,
            self.admin,
        )

        segunda = enviar_atualizacao_responsavel(
            self.vinculo.pk,
            self.usuario_responsavel,
            {"alergias": "Segunda informação"},
        )

        recusar_versao_saude(
            ficha_id=segunda.ficha_id,
            versao_id=segunda.pk,
            administrador=self.admin,
            justificativa="Informação precisa ser revisada.",
        )

        ficha = FichaSaudeAluno.objects.get(aluno=self.aluno)
        segunda.refresh_from_db()

        self.assertEqual(ficha.versao_atual_id, primeira.pk)
        self.assertEqual(
            segunda.situacao_validacao,
            VersaoFichaSaude.Situacao.RECUSADA,
        )
        self.assertEqual(
            segunda.justificativa_recusa,
            "Informação precisa ser revisada.",
        )

    def test_impedir_recusa_sem_justificativa(self):
        self.conceder_permissao(
            PermissaoAcessoSaude.Codigo.ENVIAR_ATUALIZACAO
        )

        versao = enviar_atualizacao_responsavel(
            self.vinculo.pk,
            self.usuario_responsavel,
            {"alergias": "Informação de teste"},
        )

        with self.assertRaises(ValidationError):
            recusar_versao_saude(
                ficha_id=versao.ficha_id,
                versao_id=versao.pk,
                administrador=self.admin,
                justificativa="   ",
            )

        versao.refresh_from_db()

        self.assertEqual(
            versao.situacao_validacao,
            VersaoFichaSaude.Situacao.PENDENTE,
        )

    def test_revogacao_substitui_concessao_anterior(self):
        codigo = PermissaoAcessoSaude.Codigo.ENVIAR_ATUALIZACAO

        self.conceder_permissao(codigo)

        revogacao = conceder_permissao_saude(
            vinculo_id=self.vinculo.pk,
            codigo=codigo,
            concedida=False,
            administrador=self.admin,
            justificativa="Revogação para teste.",
        )

        self.assertFalse(revogacao.concedida)

        with self.assertRaises(PermissionDenied):
            enviar_atualizacao_responsavel(
                self.vinculo.pk,
                self.usuario_responsavel,
                {"alergias": "Informação de teste"},
            )

    def test_consultar_ficha_exige_permissao(self):
        with self.assertRaises(PermissionDenied):
            consultar_ficha_saude_responsavel(
                self.vinculo.pk,
                self.usuario_responsavel,
            )

    def test_consultar_ficha_registra_auditoria(self):
        self.conceder_permissao(
            PermissaoAcessoSaude.Codigo.CONSULTAR_FICHA
        )

        resultado = consultar_ficha_saude_responsavel(
            self.vinculo.pk,
            self.usuario_responsavel,
        )

        self.assertIsNone(resultado)

        historico = HistoricoAcessoSaude.objects.filter(
            aluno=self.aluno,
            usuario=self.usuario_responsavel,
            acao=HistoricoAcessoSaude.Acao.CONSULTA,
        )

        self.assertEqual(historico.count(), 1)

    def test_enviar_e_aprovar_documento(self):
        self.conceder_permissao(
            PermissaoAcessoSaude.Codigo.ENVIAR_DOCUMENTO
        )

        arquivo = SimpleUploadedFile(
            "atestado.pdf",
            b"%PDF-1.4\nArquivo de teste",
            content_type="application/pdf",
        )

        self.arquivo_upload = arquivo

        documento = enviar_documento_saude(
            vinculo_id=self.vinculo.pk,
            usuario=self.usuario_responsavel,
            arquivo=arquivo,
            categoria=DocumentoSaude.Categoria.ATESTADO,
            descricao="Documento de teste",
        )

        self.documento_teste = documento

        self.assertEqual(
            documento.situacao,
            DocumentoSaude.Situacao.PENDENTE,
        )

        analisar_documento_saude(
            documento_id=documento.pk,
            administrador=self.admin,
            aprovado=True,
        )

        documento.refresh_from_db()

        self.assertEqual(
            documento.situacao,
            DocumentoSaude.Situacao.APROVADO,
        )
        self.assertEqual(documento.analisado_por, self.admin)
        self.assertIsNotNone(documento.analisado_em)

    def test_recusar_documento_exige_justificativa(self):
        self.conceder_permissao(
            PermissaoAcessoSaude.Codigo.ENVIAR_DOCUMENTO
        )

        arquivo = SimpleUploadedFile(
            "atestado.pdf",
            b"%PDF-1.4\nArquivo de teste",
            content_type="application/pdf",
        )

        self.arquivo_upload = arquivo

        documento = enviar_documento_saude(
            vinculo_id=self.vinculo.pk,
            usuario=self.usuario_responsavel,
            arquivo=arquivo,
            categoria=DocumentoSaude.Categoria.ATESTADO,
        )

        self.documento_teste = documento

        with self.assertRaises(ValidationError):
            analisar_documento_saude(
                documento_id=documento.pk,
                administrador=self.admin,
                aprovado=False,
                justificativa=" ",
            )

        documento.refresh_from_db()

        self.assertEqual(
            documento.situacao,
            DocumentoSaude.Situacao.PENDENTE,
        )

    def test_responsavel_baixa_documento_aprovado(self):
        self.conceder_permissao(
            PermissaoAcessoSaude.Codigo.CONSULTAR_DOCUMENTO
        )

        documento = self.criar_documento_teste(aprovado=True)

        resultado = baixar_documento_saude_responsavel(
            documento_id=documento.pk,
            vinculo_id=self.vinculo.pk,
            usuario=self.usuario_responsavel,
        )

        self.assertEqual(resultado.pk, documento.pk)
        self.assertEqual(
            resultado.arquivo.read(),
            b"%PDF-1.4\nArquivo de teste para download",
        )

        historico = HistoricoAcessoSaude.objects.filter(
            aluno=self.aluno,
            usuario=self.usuario_responsavel,
            acao=HistoricoAcessoSaude.Acao.DOWNLOAD,
        )

        self.assertEqual(historico.count(), 1)

    def test_responsavel_nao_baixa_sem_permissao_documento(self):
        documento = self.criar_documento_teste(aprovado=True)

        with self.assertRaises(PermissionDenied):
            baixar_documento_saude_responsavel(
                documento_id=documento.pk,
                vinculo_id=self.vinculo.pk,
                usuario=self.usuario_responsavel,
            )

        self.assertFalse(
            HistoricoAcessoSaude.objects.filter(
                acao=HistoricoAcessoSaude.Acao.DOWNLOAD
            ).exists()
        )

    def test_responsavel_nao_baixa_documento_pendente(self):
        self.conceder_permissao(
            PermissaoAcessoSaude.Codigo.CONSULTAR_DOCUMENTO
        )

        documento = self.criar_documento_teste(aprovado=False)

        with self.assertRaises(PermissionDenied):
            baixar_documento_saude_responsavel(
                documento_id=documento.pk,
                vinculo_id=self.vinculo.pk,
                usuario=self.usuario_responsavel,
            )

    def test_administrador_global_baixa_documento_pendente(self):
        documento = self.criar_documento_teste(aprovado=False)

        resultado = baixar_documento_saude_administrador(
            documento_id=documento.pk,
            administrador=self.admin,
        )

        self.assertEqual(resultado.pk, documento.pk)
        self.assertEqual(
            resultado.arquivo.read(),
            b"%PDF-1.4\nArquivo de teste para download",
        )

        historico = HistoricoAcessoSaude.objects.filter(
            aluno=self.aluno,
            usuario=self.admin,
            acao=HistoricoAcessoSaude.Acao.DOWNLOAD,
        )

        self.assertEqual(historico.count(), 1)

    def test_responsavel_nao_baixa_documento_de_outro_aluno(self):
        self.conceder_permissao(
            PermissaoAcessoSaude.Codigo.CONSULTAR_DOCUMENTO
        )

        documento = self.criar_documento_teste(aprovado=True)

        outra_pessoa = Pessoa.objects.create(
            nome_completo="Outro Aluno",
            cpf="93541134780",
        )

        outro_aluno = criar_aluno(
            outra_pessoa.pk,
            self.admin,
        )

        # Simula um documento pertencente a outro aluno.
        documento.aluno = outro_aluno
        documento.save(update_fields=["aluno"])

        with self.assertRaises(ValidationError):
            baixar_documento_saude_responsavel(
                documento_id=documento.pk,
                vinculo_id=self.vinculo.pk,
                usuario=self.usuario_responsavel,
            )

        self.assertFalse(
            HistoricoAcessoSaude.objects.filter(
                usuario=self.usuario_responsavel,
                acao=HistoricoAcessoSaude.Acao.DOWNLOAD,
            ).exists()
        )

    def test_administrador_institucional_baixa_documento(self):
        documento = self.criar_documento_teste(aprovado=False)

        administrador = self.criar_usuario_institucional(
            email="admin.institucional@example.com",
            perfil=VinculoInstituicao.Perfil.ADMINISTRADOR,
        )

        resultado = baixar_documento_saude_administrador(
            documento_id=documento.pk,
            administrador=administrador,
        )

        self.assertEqual(resultado.pk, documento.pk)
        self.assertEqual(
            resultado.arquivo.read(),
            b"%PDF-1.4\nArquivo de teste para download",
        )

        self.assertTrue(
            HistoricoAcessoSaude.objects.filter(
                aluno=self.aluno,
                usuario=administrador,
                acao=HistoricoAcessoSaude.Acao.DOWNLOAD,
            ).exists()
        )

    def test_colaborador_nao_baixa_documento_pelo_servico_administrativo(self):
        documento = self.criar_documento_teste(aprovado=False)

        colaborador = self.criar_usuario_institucional(
            email="colaborador@example.com",
            perfil=VinculoInstituicao.Perfil.COLABORADOR,
        )

        with self.assertRaises(PermissionDenied):
            baixar_documento_saude_administrador(
                documento_id=documento.pk,
                administrador=colaborador,
            )

        self.assertFalse(
            HistoricoAcessoSaude.objects.filter(
                usuario=colaborador,
                acao=HistoricoAcessoSaude.Acao.DOWNLOAD,
            ).exists()
        )