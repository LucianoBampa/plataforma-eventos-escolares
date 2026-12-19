
from django.contrib import admin
from .models import Instituicao


@admin.register(Instituicao)
class InstituicaoAdmin(admin.ModelAdmin):

    list_display = (
        "id",
        "nome_fantasia",
        "razao_social",
        "cnpj",
        "cidade",
        "estado",
        "ativa",
    )

    list_filter = (
        "ativa",
        "estado",
        "cidade",
    )

    search_fields = (
        "nome_fantasia",
        "razao_social",
        "cnpj",
    )

    ordering = (
        "nome_fantasia",
    )

    readonly_fields = (
        "criada_em",
        "atualizada_em",
    )

    fieldsets = (
        ("Identificação", {
            "fields": (
                "razao_social",
                "nome_fantasia",
                "cnpj",
            )
        }),

        ("Contato", {
            "fields": (
                "email",
                "telefone",
            )
        }),

        ("Endereço", {
            "fields": (
                "cep",
                "logradouro",
                "numero",
                "complemento",
                "bairro",
                "cidade",
                "estado",
            )
        }),

        ("Controle", {
            "fields": (
                "ativa",
                "criada_em",
                "atualizada_em",
            )
        }),
    )
