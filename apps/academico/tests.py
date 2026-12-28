
from datetime import date

from django.core.exceptions import ValidationError
from django.test import TestCase

from apps.academico.models import (
    NivelEnsino,
    AnoLetivo,
    Turma,
    AlocacaoTurma,
)
from apps.academico.services import (
    cadastrar_nivel_ensino,
    vincular_nivel_instituicao,
    criar_ano_letivo,
    encerrar_ano_letivo,
    criar_turma,
    criar_alocacao_turma,
    encerrar_alocacao_turma,
    transferir_alocacao_turma,
)
from apps.alunos.services import criar_aluno
from apps.instituicoes.models import (
    Instituicao,
    VinculoInstituicao,
)
from apps.instituicoes.validators import calcular_digito_verificador
from apps.matriculas.models import Matricula
from apps.matriculas.services import criar_matricula
from apps.pessoas.models import Pessoa
from apps.usuarios.models import Usuario


class AcademicoDomainTests(TestCase):

    def setUp(self):
        self.admin_geral = Usuario.objects.create_superuser(
            email="admin.academico@example.com",
            password="SenhaAdmin123",
        )

        self.instituicao_a = self.criar_instituicao(
            "Instituição A",
            "123456780001",
        )

        self.instituicao_b = self.criar_instituicao(
            "Instituição B",
            "987654320001",
        )

        self.admin_institucional = self.criar_usuario_institucional(
            "admin.institucional@example.com",
            "52998224725",
        )

        self.colaborador = self.criar_usuario_institucional(
            "colaborador@example.com",
            "11144477735",
        )

        self.responsavel = self.criar_usuario_responsavel(
            "responsavel@example.com",
            "93541134780",
        )

        VinculoInstituicao.objects.create(
            usuario=self.admin_institucional,
            instituicao=self.instituicao_a,
            perfil=VinculoInstituicao.Perfil.ADMINISTRADOR,
            ativo=True,
        )

        VinculoInstituicao.objects.create(
            usuario=self.colaborador,
            instituicao=self.instituicao_a,
            perfil=VinculoInstituicao.Perfil.COLABORADOR,
            ativo=True,
        )

        self.nivel = cadastrar_nivel_ensino(
            nome="Ensino Fundamental",
            administrador=self.admin_geral,
            descricao="Ensino Fundamental",
            ordem=1,
        )

        self.nivel_instituicao = vincular_nivel_instituicao(
            instituicao_id=self.instituicao_a.pk,
            nivel_id=self.nivel.pk,
            administrador=self.admin_institucional,
        )

        self.ano_letivo = criar_ano_letivo(
            instituicao_id=self.instituicao_a.pk,
            ano=2026,
            data_inicio=date(2026, 1, 1),
            data_fim=date(2026, 12, 31),
            administrador=self.admin_institucional,
        )

        self.aluno = self.criar_aluno(
            "Aluno de Teste",
            "27614245808",
        )

        self.matricula = self.criar_matricula(
            self.aluno,
            self.instituicao_a,
            "MAT-001",
        )

    # --------------------------------------------------------
    # AUXILIARES
    # --------------------------------------------------------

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
            nome_completo=email,
            cpf=cpf,
        )

        return Usuario.objects.create_user(
            email=email,
            password="SenhaInstitucional123",
            pessoa=pessoa,
            tipo_conta=Usuario.TipoConta.INSTITUCIONAL,
        )

    def criar_usuario_responsavel(self, email, cpf):
        pessoa = Pessoa.objects.create(
            nome_completo=email,
            cpf=cpf,
        )

        return Usuario.objects.create_user(
            email=email,
            password="SenhaResponsavel123",
            pessoa=pessoa,
            tipo_conta=Usuario.TipoConta.RESPONSAVEL,
        )

    def criar_aluno(self, nome, cpf):
        pessoa = Pessoa.objects.create(
            nome_completo=nome,
            cpf=cpf,
        )

        return criar_aluno(
            pessoa_id=pessoa.pk,
            administrador=self.admin_geral,
        )

    def criar_matricula(self, aluno, instituicao, codigo):
        return criar_matricula(
            aluno_id=aluno.pk,
            instituicao_id=instituicao.pk,
            codigo=codigo,
            administrador=self.admin_geral,
            data_inicio=date(2026, 1, 1),
        )

    def criar_turma(self, nome, capacidade=None):
        return criar_turma(
            ano_letivo_id=self.ano_letivo.pk,
            nivel_instituicao_id=self.nivel_instituicao.pk,
            nome=nome,
            administrador=self.admin_institucional,
            capacidade=capacidade,
        )

    # --------------------------------------------------------
    # CATÁLOGO GLOBAL
    # --------------------------------------------------------

    def test_administrador_geral_pode_cadastrar_nivel(self):
        nivel = cadastrar_nivel_ensino(
            nome="Ensino Médio",
            administrador=self.admin_geral,
        )

        self.assertEqual(nivel.nome, "Ensino Médio")
        self.assertTrue(nivel.ativo)

    def test_administrador_institucional_nao_pode_cadastrar_nivel_global(self):
        with self.assertRaises(ValidationError):
            cadastrar_nivel_ensino(
                nome="Ensino Médio",
                administrador=self.admin_institucional,
            )

        self.assertEqual(NivelEnsino.objects.count(), 1)

    # --------------------------------------------------------
    # VÍNCULOS DE NÍVEIS
    # --------------------------------------------------------

    def test_administrador_institucional_pode_vincular_nivel(self):
        nivel = cadastrar_nivel_ensino(
            nome="Educação Infantil",
            administrador=self.admin_geral,
        )

        vinculo = vincular_nivel_instituicao(
            instituicao_id=self.instituicao_a.pk,
            nivel_id=nivel.pk,
            administrador=self.admin_institucional,
        )

        self.assertEqual(vinculo.instituicao, self.instituicao_a)
        self.assertEqual(vinculo.nivel, nivel)
        self.assertTrue(vinculo.ativo)

    def test_impedir_colaborador_de_vincular_nivel(self):
        nivel = cadastrar_nivel_ensino(
            nome="Ensino Médio",
            administrador=self.admin_geral,
        )

        with self.assertRaises(ValidationError):
            vincular_nivel_instituicao(
                instituicao_id=self.instituicao_a.pk,
                nivel_id=nivel.pk,
                administrador=self.colaborador,
            )

    # --------------------------------------------------------
    # ISOLAMENTO INSTITUCIONAL
    # --------------------------------------------------------

    def test_administrador_nao_pode_criar_ano_em_outra_instituicao(self):
        with self.assertRaises(ValidationError):
            criar_ano_letivo(
                instituicao_id=self.instituicao_b.pk,
                ano=2026,
                data_inicio=date(2026, 1, 1),
                data_fim=date(2026, 12, 31),
                administrador=self.admin_institucional,
            )

        self.assertEqual(AnoLetivo.objects.count(), 1)

    def test_responsavel_nao_pode_criar_ano_letivo(self):
        with self.assertRaises(ValidationError):
            criar_ano_letivo(
                instituicao_id=self.instituicao_a.pk,
                ano=2027,
                data_inicio=date(2027, 1, 1),
                data_fim=date(2027, 12, 31),
                administrador=self.responsavel,
            )

        self.assertEqual(AnoLetivo.objects.count(), 1)

    def test_impedir_operacao_com_usuario_inativo(self):
        self.admin_institucional.is_active = False
        self.admin_institucional.save(update_fields=["is_active"])

        with self.assertRaises(ValidationError):
            criar_ano_letivo(
                instituicao_id=self.instituicao_a.pk,
                ano=2027,
                data_inicio=date(2027, 1, 1),
                data_fim=date(2027, 12, 31),
                administrador=self.admin_institucional,
            )

    def test_impedir_operacao_em_instituicao_inativa(self):
        self.instituicao_a.ativa = False
        self.instituicao_a.save(update_fields=["ativa"])

        with self.assertRaises(ValidationError):
            criar_ano_letivo(
                instituicao_id=self.instituicao_a.pk,
                ano=2027,
                data_inicio=date(2027, 1, 1),
                data_fim=date(2027, 12, 31),
                administrador=self.admin_institucional,
            )

    # --------------------------------------------------------
    # ANOS LETIVOS
    # --------------------------------------------------------

    def test_criar_ano_letivo_com_dados_validos(self):
        ano = criar_ano_letivo(
            instituicao_id=self.instituicao_a.pk,
            ano=2027,
            data_inicio=date(2027, 1, 1),
            data_fim=date(2027, 12, 31),
            administrador=self.admin_institucional,
        )

        self.assertEqual(ano.ano, 2027)
        self.assertEqual(ano.instituicao, self.instituicao_a)

    def test_encerrar_ano_letivo_preservando_registro(self):
        ano = encerrar_ano_letivo(
            self.ano_letivo.pk,
            self.admin_institucional,
        )

        self.assertEqual(
            ano.situacao,
            AnoLetivo.Situacao.ENCERRADO,
        )

        self.assertTrue(
            AnoLetivo.objects.filter(pk=ano.pk).exists()
        )

    def test_impedir_criar_turma_em_ano_encerrado(self):
        encerrar_ano_letivo(
            self.ano_letivo.pk,
            self.admin_institucional,
        )

        with self.assertRaises(ValidationError):
            self.criar_turma("Turma A")

    # --------------------------------------------------------
    # TURMAS
    # --------------------------------------------------------

    def test_criar_turma_com_dados_validos(self):
        turma = self.criar_turma("6º Ano A", capacidade=30)

        self.assertEqual(turma.nome, "6º Ano A")
        self.assertEqual(turma.capacidade, 30)
        self.assertEqual(turma.ano_letivo, self.ano_letivo)

    def test_impedir_turma_com_nivel_de_outra_instituicao(self):
        nivel = cadastrar_nivel_ensino(
            nome="Ensino Médio",
            administrador=self.admin_geral,
        )

        nivel_outra_instituicao = vincular_nivel_instituicao(
            instituicao_id=self.instituicao_b.pk,
            nivel_id=nivel.pk,
            administrador=self.admin_geral,
        )

        with self.assertRaises(ValidationError):
            criar_turma(
                ano_letivo_id=self.ano_letivo.pk,
                nivel_instituicao_id=nivel_outra_instituicao.pk,
                nome="Turma Inválida",
                administrador=self.admin_institucional,
            )

    # --------------------------------------------------------
    # ALOCAÇÕES
    # --------------------------------------------------------

    def test_criar_alocacao_com_dados_validos(self):
        turma = self.criar_turma("6º Ano A", capacidade=30)

        alocacao = criar_alocacao_turma(
            matricula_id=self.matricula.pk,
            turma_id=turma.pk,
            data_inicio=date(2026, 2, 1),
            administrador=self.admin_institucional,
        )

        self.assertEqual(alocacao.matricula, self.matricula)
        self.assertEqual(alocacao.turma, turma)
        self.assertEqual(
            alocacao.situacao,
            AlocacaoTurma.Situacao.ATIVA,
        )
        self.assertEqual(alocacao.matricula_ativa_ano, self.matricula)

    def test_impedir_segunda_alocacao_ativa_no_mesmo_ano(self):
        turma_a = self.criar_turma("6º Ano A")
        turma_b = self.criar_turma("6º Ano B")

        criar_alocacao_turma(
            self.matricula.pk,
            turma_a.pk,
            date(2026, 2, 1),
            self.admin_institucional,
        )

        with self.assertRaises(ValidationError):
            criar_alocacao_turma(
                self.matricula.pk,
                turma_b.pk,
                date(2026, 2, 1),
                self.admin_institucional,
            )

        self.assertEqual(AlocacaoTurma.objects.count(), 1)

    def test_impedir_alocacao_quando_turma_atingir_capacidade(self):
        turma = self.criar_turma("6º Ano A", capacidade=1)

        criar_alocacao_turma(
            self.matricula.pk,
            turma.pk,
            date(2026, 2, 1),
            self.admin_institucional,
        )

        outro_aluno = self.criar_aluno(
            "Segundo Aluno",
            "12345678909",
        )

        outra_matricula = self.criar_matricula(
            outro_aluno,
            self.instituicao_a,
            "MAT-002",
        )

        with self.assertRaises(ValidationError):
            criar_alocacao_turma(
                outra_matricula.pk,
                turma.pk,
                date(2026, 2, 1),
                self.admin_institucional,
            )

        self.assertEqual(
            AlocacaoTurma.objects.filter(
                turma=turma,
                situacao=AlocacaoTurma.Situacao.ATIVA,
            ).count(),
            1,
        )

    def test_impedir_alocacao_antes_do_inicio_da_matricula(self):
        turma = self.criar_turma("6º Ano A")

        with self.assertRaises(ValidationError):
            criar_alocacao_turma(
                self.matricula.pk,
                turma.pk,
                date(2025, 12, 31),
                self.admin_institucional,
            )

    def test_encerrar_alocacao_preservando_historico(self):
        turma = self.criar_turma("6º Ano A")

        alocacao = criar_alocacao_turma(
            self.matricula.pk,
            turma.pk,
            date(2026, 2, 1),
            self.admin_institucional,
        )

        resultado = encerrar_alocacao_turma(
            alocacao.pk,
            self.admin_institucional,
            motivo="Encerramento da alocação.",
            data_encerramento=date(2026, 6, 30),
        )

        self.assertEqual(
            resultado.situacao,
            AlocacaoTurma.Situacao.ENCERRADA,
        )
        self.assertIsNone(resultado.matricula_ativa_ano)
        self.assertEqual(AlocacaoTurma.objects.count(), 1)

    def test_transferir_alocacao_preservando_historico(self):
        turma_a = self.criar_turma("6º Ano A")
        turma_b = self.criar_turma("6º Ano B")

        anterior = criar_alocacao_turma(
            self.matricula.pk,
            turma_a.pk,
            date(2026, 2, 1),
            self.admin_institucional,
        )

        nova = transferir_alocacao_turma(
            alocacao_id=anterior.pk,
            nova_turma_id=turma_b.pk,
            administrador=self.admin_institucional,
            motivo="Reorganização de turma.",
            data_transferencia=date(2026, 3, 1),
        )

        anterior.refresh_from_db()

        self.assertEqual(
            anterior.situacao,
            AlocacaoTurma.Situacao.TRANSFERIDA,
        )
        self.assertIsNone(anterior.matricula_ativa_ano)

        self.assertEqual(nova.situacao, AlocacaoTurma.Situacao.ATIVA)
        self.assertEqual(nova.turma, turma_b)
        self.assertEqual(nova.matricula_ativa_ano, self.matricula)

        self.assertEqual(AlocacaoTurma.objects.count(), 2)
