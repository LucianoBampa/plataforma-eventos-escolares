
from datetime import date, timedelta

from django.core.exceptions import ValidationError
from django.test import TestCase

from apps.alunos.models import Aluno
from apps.alunos.services import criar_aluno
from apps.instituicoes.models import Instituicao
from apps.instituicoes.validators import calcular_digito_verificador
from apps.matriculas.models import Matricula
from apps.matriculas.services import (
    cancelar_matricula,
    criar_matricula,
    encerrar_matricula,
    transferir_matricula,
)
from apps.pessoas.models import Pessoa
from apps.usuarios.models import Usuario


class MatriculasDomainTests(TestCase):

    def setUp(self):
        self.admin = Usuario.objects.create_superuser(
            email="admin.matriculas@example.com",
            password="SenhaAdmin123",
        )

        self.pessoa = Pessoa.objects.create(
            nome_completo="Aluno de Matrícula",
            cpf="52998224725",
        )

        self.aluno = criar_aluno(self.pessoa.pk, self.admin)

        self.instituicao_a = self.criar_instituicao(
            "Instituição A",
            "123456780001",
        )

        self.instituicao_b = self.criar_instituicao(
            "Instituição B",
            "987654320001",
        )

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

    def criar_matricula(self, codigo="MAT-001", **kwargs):
        return criar_matricula(
            aluno_id=self.aluno.pk,
            instituicao_id=self.instituicao_a.pk,
            codigo=codigo,
            administrador=self.admin,
            **kwargs,
        )

    def test_criar_matricula_com_dados_validos(self):
        matricula = self.criar_matricula()

        self.assertEqual(matricula.aluno, self.aluno)
        self.assertEqual(matricula.instituicao, self.instituicao_a)
        self.assertEqual(matricula.situacao, Matricula.Situacao.ATIVA)
        self.assertEqual(matricula.matricula_ativa_aluno, self.aluno)
        self.assertIsNone(matricula.data_fim)

    def test_impedir_segunda_matricula_ativa_para_o_aluno(self):
        self.criar_matricula()

        with self.assertRaises(ValidationError):
            criar_matricula(
                aluno_id=self.aluno.pk,
                instituicao_id=self.instituicao_b.pk,
                codigo="MAT-002",
                administrador=self.admin,
            )

        self.assertEqual(Matricula.objects.count(), 1)

    def test_impedir_matricula_para_aluno_inativo(self):
        self.aluno.ativo = False
        self.aluno.save(update_fields=["ativo"])

        with self.assertRaises(ValidationError):
            self.criar_matricula()

        self.assertEqual(Matricula.objects.count(), 0)

    def test_impedir_matricula_em_instituicao_inativa(self):
        self.instituicao_a.ativa = False
        self.instituicao_a.save(update_fields=["ativa"])

        with self.assertRaises(ValidationError):
            self.criar_matricula()

        self.assertEqual(Matricula.objects.count(), 0)

    def test_transferir_matricula_preservando_historico(self):
        anterior = self.criar_matricula()

        nova = transferir_matricula(
            matricula_id=anterior.pk,
            instituicao_destino_id=self.instituicao_b.pk,
            novo_codigo="MAT-002",
            administrador=self.admin,
            motivo="Transferência solicitada pela família",
        )

        anterior.refresh_from_db()

        self.assertEqual(
            anterior.situacao,
            Matricula.Situacao.TRANSFERIDA,
        )
        self.assertEqual(
            anterior.instituicao_destino,
            self.instituicao_b,
        )
        self.assertEqual(
            anterior.motivo_encerramento,
            "Transferência solicitada pela família",
        )
        self.assertEqual(anterior.encerrada_por, self.admin)
        self.assertIsNotNone(anterior.data_fim)

        self.assertEqual(nova.situacao, Matricula.Situacao.ATIVA)
        self.assertEqual(nova.instituicao, self.instituicao_b)
        self.assertEqual(nova.matricula_ativa_aluno, self.aluno)

        self.assertEqual(Matricula.objects.count(), 2)

    def test_reverter_transferencia_quando_novo_codigo_ja_existe(self):
        self.criar_matricula("MAT-001")

        # Outra matrícula histórica já utiliza o código pretendido.
        outra_pessoa = Pessoa.objects.create(
            nome_completo="Outro Aluno",
            cpf="11144477735",
        )
        outro_aluno = criar_aluno(outra_pessoa.pk, self.admin)

        criar_matricula(
            aluno_id=outro_aluno.pk,
            instituicao_id=self.instituicao_a.pk,
            codigo="MAT-002",
            administrador=self.admin,
        )

        anterior = Matricula.objects.get(codigo="MAT-001")

        with self.assertRaises(ValidationError):
            transferir_matricula(
                matricula_id=anterior.pk,
                instituicao_destino_id=self.instituicao_b.pk,
                novo_codigo="MAT-002",
                administrador=self.admin,
            )

        anterior.refresh_from_db()

        self.assertEqual(anterior.situacao, Matricula.Situacao.ATIVA)
        self.assertIsNone(anterior.data_fim)
        self.assertEqual(
            anterior.matricula_ativa_aluno,
            self.aluno,
        )

    def test_impedir_transferencia_para_mesma_instituicao(self):
        anterior = self.criar_matricula()

        with self.assertRaises(ValidationError):
            transferir_matricula(
                matricula_id=anterior.pk,
                instituicao_destino_id=self.instituicao_a.pk,
                novo_codigo="MAT-002",
                administrador=self.admin,
            )

        anterior.refresh_from_db()
        self.assertEqual(anterior.situacao, Matricula.Situacao.ATIVA)

    def test_encerrar_matricula_preservando_motivo_e_responsavel(self):
        matricula = self.criar_matricula()

        resultado = encerrar_matricula(
            matricula_id=matricula.pk,
            administrador=self.admin,
            motivo="Aluno transferido para outra etapa.",
        )

        resultado.refresh_from_db()

        self.assertEqual(
            resultado.situacao,
            Matricula.Situacao.ENCERRADA,
        )
        self.assertEqual(
            resultado.motivo_encerramento,
            "Aluno transferido para outra etapa.",
        )
        self.assertEqual(resultado.encerrada_por, self.admin)
        self.assertIsNotNone(resultado.data_fim)
        self.assertIsNone(resultado.matricula_ativa_aluno)

    def test_impedir_encerramento_sem_motivo(self):
        matricula = self.criar_matricula()

        with self.assertRaises(ValidationError):
            encerrar_matricula(
                matricula_id=matricula.pk,
                administrador=self.admin,
                motivo="",
            )

        matricula.refresh_from_db()
        self.assertEqual(matricula.situacao, Matricula.Situacao.ATIVA)

    def test_cancelar_matricula_preservando_historico(self):
        matricula = self.criar_matricula()

        resultado = cancelar_matricula(
            matricula_id=matricula.pk,
            administrador=self.admin,
            motivo="Cancelamento administrativo.",
        )

        resultado.refresh_from_db()

        self.assertEqual(
            resultado.situacao,
            Matricula.Situacao.CANCELADA,
        )
        self.assertEqual(
            resultado.motivo_encerramento,
            "Cancelamento administrativo.",
        )
        self.assertEqual(resultado.encerrada_por, self.admin)
        self.assertIsNone(resultado.matricula_ativa_aluno)

    def test_permitir_cancelamento_antes_da_data_de_inicio(self):
        data_inicio = date.today() + timedelta(days=30)

        matricula = self.criar_matricula(
            codigo="MAT-FUTURA",
            data_inicio=data_inicio,
        )

        resultado = cancelar_matricula(
            matricula_id=matricula.pk,
            administrador=self.admin,
            motivo="Inscrição cancelada antes do início.",
            data_cancelamento=date.today(),
        )

        self.assertEqual(
            resultado.situacao,
            Matricula.Situacao.CANCELADA,
        )
        self.assertLess(resultado.data_fim, resultado.data_inicio)

    def test_impedir_transferencia_de_matricula_encerrada(self):
        matricula = self.criar_matricula()

        encerrar_matricula(
            matricula_id=matricula.pk,
            administrador=self.admin,
            motivo="Encerramento de teste.",
        )

        with self.assertRaises(ValidationError):
            transferir_matricula(
                matricula_id=matricula.pk,
                instituicao_destino_id=self.instituicao_b.pk,
                novo_codigo="MAT-002",
                administrador=self.admin,
            )

    def test_impedir_exclusao_fisica(self):
        matricula = self.criar_matricula()

        with self.assertRaises(ValidationError):
            matricula.delete()

        self.assertTrue(
            Matricula.objects.filter(pk=matricula.pk).exists()
        )

    def test_impedir_operacao_sem_administrador(self):
        with self.assertRaises(ValidationError):
            criar_matricula(
                aluno_id=self.aluno.pk,
                instituicao_id=self.instituicao_a.pk,
                codigo="MAT-SEM-ADMIN",
                administrador=None,
            )
