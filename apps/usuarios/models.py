
from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models


class UsuarioManager(BaseUserManager):

    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("O e-mail é obrigatório.")

        if extra_fields.get("is_superuser", False):
            raise ValueError(
                "Utilize create_superuser() para criar um superusuário."
            )

        pessoa = extra_fields.get("pessoa")
        tipo_conta = extra_fields.get("tipo_conta")

        if not pessoa:
            raise ValueError(
                "Conta comum precisa estar vinculada a uma pessoa."
            )

        tipos_validos = [
            escolha[0] for escolha in self.model.TipoConta.choices
        ]

        if tipo_conta not in tipos_validos:
            raise ValueError("Informe um tipo de conta válido.")

        if extra_fields.get("is_staff", False):
            raise ValueError("Contas comuns não podem ter is_staff=True.")

        email = self.normalize_email(email)

        usuario = self.model(email=email, **extra_fields)
        usuario.set_password(password)
        usuario.save(using=self._db)

        return usuario

    def create_superuser(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("O e-mail é obrigatório.")

        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)
        extra_fields.setdefault("pessoa", None)
        extra_fields.setdefault("tipo_conta", None)

        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superusuário precisa ter is_staff=True.")

        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superusuário precisa ter is_superuser=True.")

        email = self.normalize_email(email)

        usuario = self.model(email=email, **extra_fields)
        usuario.set_password(password)
        usuario.save(using=self._db)

        return usuario
class Usuario(AbstractUser):
    class TipoConta(models.TextChoices):
        INSTITUCIONAL = "INSTITUCIONAL", "Institucional"
        RESPONSAVEL = "RESPONSAVEL", "Responsável"

    username = None

    email = models.EmailField(
        unique=True,
        verbose_name="E-mail"
    )

    pessoa = models.ForeignKey(
        "pessoas.Pessoa",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="contas",
        verbose_name="Pessoa"
    )

    tipo_conta = models.CharField(
        max_length=15,
        choices=TipoConta.choices,
        null=True,
        blank=True,
        verbose_name="Tipo de conta"
    )

    objects = UsuarioManager()
    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["pessoa", "tipo_conta"],
                name="unique_pessoa_tipo_conta"
            )
        ]

    def __str__(self):
        return self.email
