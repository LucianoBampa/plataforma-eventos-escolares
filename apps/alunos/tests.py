from datetime import date

from django.core.exceptions import ValidationError
from django.test import TestCase

from apps.alunos.models import Aluno, PermissaoResponsavelAluno, ResponsavelAluno
from apps.alunos.services import (
    criar_aluno,
    criar_vinculo_responsavel_aluno,
    encerrar_vinculo,
    exigir_permissao_responsavel,
    inativar_aluno,
    reativar_vinculo,
    registrar_decisao_permissao,
    responsavel_tem_permissao,
    suspender_vinculo,
)
from apps.pessoas.models import Pessoa
from apps.responsaveis.services import cadastrar_responsavel
from apps.usuarios.models import Usuario


class AlunosDomainTests(TestCase):
    def setUp(self):
        self.admin = Usuario.objects.create_superuser(
            email="admin.alunos@example.com", password="SenhaAdmin123"
        )
        self.pessoa_aluno = Pessoa.objects.create(
            nome_completo="Aluno de Teste", cpf="52998224725", data_nascimento=date(2012, 5, 10)
        )
        self.responsavel = cadastrar_responsavel(
            nome_completo="Responsável de Teste",
            cpf="11144477735",
            data_nascimento=date(1985, 5, 10),
            telefone_celular="17999999999",
            email="responsavel.aluno@example.com",
            senha="SenhaResponsavel123",
        )

    def criar_aluno(self):
        return criar_aluno(self.pessoa_aluno.pk, self.admin)

    def criar_vinculo(self):
        aluno = self.criar_aluno()
        return criar_vinculo_responsavel_aluno(
            self.responsavel.pk, aluno.pk, self.admin,
            parentesco="Mãe", responsabilidade_legal=True,
        )

    def test_criar_aluno_reutiliza_pessoa_e_cpf(self):
        aluno = self.criar_aluno()
        self.assertEqual(aluno.pessoa_id, self.pessoa_aluno.pk)
        self.assertEqual(aluno.pessoa.cpf, "52998224725")
        self.assertEqual(Pessoa.objects.count(), 2)
        self.assertTrue(aluno.ativo)

    def test_impedir_segundo_aluno_para_mesma_pessoa(self):
        self.criar_aluno()
        with self.assertRaises(ValidationError):
            criar_aluno(self.pessoa_aluno.pk, self.admin)

    def test_impedir_criacao_para_pessoa_inexistente(self):
        with self.assertRaises(ValidationError):
            criar_aluno(999999, self.admin)

    def test_impedir_criacao_sem_administrador(self):
        with self.assertRaises(ValidationError):
            criar_aluno(self.pessoa_aluno.pk, None)

    def test_inativar_aluno_sem_excluir_historico(self):
        aluno = self.criar_aluno()
        vinculo = criar_vinculo_responsavel_aluno(
            self.responsavel.pk, aluno.pk, self.admin
        )
        inativar_aluno(aluno.pk, self.admin, "Cadastro encerrado")
        aluno.refresh_from_db()
        vinculo.refresh_from_db()
        self.assertFalse(aluno.ativo)
        self.assertEqual(ResponsavelAluno.objects.count(), 1)
        self.assertEqual(vinculo.situacao, ResponsavelAluno.Situacao.ATIVO)

    def test_criar_vinculo_com_dados_corretos(self):
        vinculo = self.criar_vinculo()
        self.assertEqual(vinculo.situacao, ResponsavelAluno.Situacao.ATIVO)
        self.assertTrue(vinculo.responsabilidade_legal)
        self.assertEqual(vinculo.validado_por, self.admin)
        self.assertIsNone(vinculo.data_fim)

    def test_impedir_vinculo_ativo_duplicado(self):
        self.criar_vinculo()
        aluno = Aluno.objects.get(pessoa=self.pessoa_aluno)
        with self.assertRaises(ValidationError):
            criar_vinculo_responsavel_aluno(self.responsavel.pk, aluno.pk, self.admin)

    def test_impedir_vinculo_para_responsavel_inativo(self):
        self.responsavel.ativo = False
        self.responsavel.save(update_fields=["ativo"])
        aluno = self.criar_aluno()
        with self.assertRaises(ValidationError):
            criar_vinculo_responsavel_aluno(self.responsavel.pk, aluno.pk, self.admin)

    def test_suspender_e_reativar_preservando_periodo_anterior(self):
        original = self.criar_vinculo()
        suspender_vinculo(original.pk, self.admin)
        original.refresh_from_db()
        self.assertEqual(original.situacao, ResponsavelAluno.Situacao.SUSPENSO)
        self.assertIsNotNone(original.data_fim)
        novo = reativar_vinculo(original.pk, self.admin)
        self.assertNotEqual(original.pk, novo.pk)
        self.assertEqual(novo.situacao, ResponsavelAluno.Situacao.ATIVO)
        self.assertEqual(ResponsavelAluno.objects.count(), 2)

    def test_encerrar_exige_motivo_e_preserva_historico(self):
        vinculo = self.criar_vinculo()
        with self.assertRaises(ValidationError):
            encerrar_vinculo(vinculo.pk, self.admin, "")
        encerrar_vinculo(vinculo.pk, self.admin, "Fim da responsabilidade")
        vinculo.refresh_from_db()
        self.assertEqual(vinculo.situacao, ResponsavelAluno.Situacao.ENCERRADO)
        self.assertEqual(vinculo.motivo_encerramento, "Fim da responsabilidade")

    def test_impedir_reativar_se_aluno_inativo(self):
        vinculo = self.criar_vinculo()
        suspender_vinculo(vinculo.pk, self.admin)
        inativar_aluno(vinculo.aluno_id, self.admin)
        with self.assertRaises(ValidationError):
            reativar_vinculo(vinculo.pk, self.admin)

    def test_permissao_nao_e_concedida_automaticamente_por_responsabilidade_legal(self):
        vinculo = self.criar_vinculo()
        self.assertTrue(vinculo.responsabilidade_legal)
        self.assertFalse(responsavel_tem_permissao(
            self.responsavel.pk, vinculo.aluno_id,
            PermissaoResponsavelAluno.Codigo.RESERVAR,
        ))

    def test_conceder_e_revogar_permissao_mantendo_historico(self):
        vinculo = self.criar_vinculo()
        concedida = registrar_decisao_permissao(
            vinculo.pk, PermissaoResponsavelAluno.Codigo.RESERVAR, True, self.admin
        )
        self.assertTrue(responsavel_tem_permissao(
            self.responsavel.pk, vinculo.aluno_id,
            PermissaoResponsavelAluno.Codigo.RESERVAR,
        ))
        revogada = registrar_decisao_permissao(
            vinculo.pk, PermissaoResponsavelAluno.Codigo.RESERVAR, False, self.admin,
            "Permissão revogada administrativamente",
        )
        concedida.refresh_from_db()
        self.assertIsNotNone(concedida.fim_vigencia)
        self.assertIsNone(revogada.fim_vigencia)
        self.assertFalse(revogada.concedida)
        self.assertFalse(responsavel_tem_permissao(
            self.responsavel.pk, vinculo.aluno_id,
            PermissaoResponsavelAluno.Codigo.RESERVAR,
        ))
        self.assertEqual(PermissaoResponsavelAluno.objects.count(), 2)

    def test_exigir_permissao_bloqueia_sem_autorizacao(self):
        vinculo = self.criar_vinculo()
        with self.assertRaises(ValidationError):
            exigir_permissao_responsavel(
                self.responsavel.pk, vinculo.aluno_id,
                PermissaoResponsavelAluno.Codigo.CONSULTAR_CADASTRO,
            )

    def test_exigir_permissao_permite_com_vinculo_e_permissao(self):
        vinculo = self.criar_vinculo()
        registrar_decisao_permissao(
            vinculo.pk, PermissaoResponsavelAluno.Codigo.CONSULTAR_CADASTRO, True, self.admin
        )
        exigir_permissao_responsavel(
            self.responsavel.pk, vinculo.aluno_id,
            PermissaoResponsavelAluno.Codigo.CONSULTAR_CADASTRO,
        )

    def test_permissao_bloqueada_quando_vinculo_suspenso(self):
        vinculo = self.criar_vinculo()
        registrar_decisao_permissao(
            vinculo.pk, PermissaoResponsavelAluno.Codigo.RESERVAR, True, self.admin
        )
        suspender_vinculo(vinculo.pk, self.admin)
        self.assertFalse(responsavel_tem_permissao(
            self.responsavel.pk, vinculo.aluno_id,
            PermissaoResponsavelAluno.Codigo.RESERVAR,
        ))

    def test_impedir_codigo_de_permissao_invalido(self):
        vinculo = self.criar_vinculo()
        with self.assertRaises(ValidationError):
            registrar_decisao_permissao(vinculo.pk, "permissao_inventada", True, self.admin)

    def test_impedir_alteracao_de_permissao_em_vinculo_encerrado(self):
        vinculo = self.criar_vinculo()
        encerrar_vinculo(vinculo.pk, self.admin, "Encerramento")
        with self.assertRaises(ValidationError):
            registrar_decisao_permissao(
                vinculo.pk, PermissaoResponsavelAluno.Codigo.RESERVAR, True, self.admin
            )
