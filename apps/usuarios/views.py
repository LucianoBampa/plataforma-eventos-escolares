from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect
from django.contrib import messages

from apps.instituicoes.models import VinculoInstituicao

from django.contrib.auth.views import LoginView
from django.urls import reverse

from apps.responsaveis.models import Responsavel

class LoginViewPersonalizado(LoginView):

    template_name = "registration/login.html"

    def get_success_url(self):

        # Preserva o destino solicitado, quando for seguro.
        destino = self.get_redirect_url()

        if destino:
            return destino

        usuario = self.request.user

        if usuario.is_superuser:
            return reverse("admin:index")

        if usuario.tipo_conta == usuario.TipoConta.INSTITUCIONAL:
            return reverse("selecionar_instituicao")

        if usuario.tipo_conta == usuario.TipoConta.RESPONSAVEL:
            return reverse("inicio_responsavel")

        return reverse("login")


@login_required
def selecionar_instituicao(request):

    if request.user.tipo_conta != request.user.TipoConta.INSTITUCIONAL:
        messages.error(
            request,
            "Esta área é exclusiva para contas institucionais."
        )
        return redirect("login")

    vinculos = VinculoInstituicao.objects.filter(
        usuario=request.user,
        ativo=True,
        instituicao__ativa=True,
    ).select_related("instituicao")

    if not vinculos.exists():
        request.session.pop("instituicao_id", None)
        messages.error(
            request,
            "Você não possui vínculo ativo com nenhuma instituição."
        )
        return render(
            request,
            "registration/sem_instituicao.html"
        )

    if request.method == "POST":

        vinculo_id = request.POST.get("vinculo")

        vinculo = vinculos.filter(
            id=vinculo_id
        ).first()

        if vinculo is None:
            messages.error(
                request,
                "Seleção inválida. Escolha uma instituição disponível."
            )
            return redirect("selecionar_instituicao")

        request.session["instituicao_id"] = vinculo.instituicao_id

        return redirect("inicio_institucional")

    if vinculos.count() == 1:
        vinculo = vinculos.first()

        request.session["instituicao_id"] = vinculo.instituicao_id

        return redirect("inicio_institucional")

    return render(
        request,
        "registration/selecionar_instituicao.html",
        {"vinculos": vinculos}
    )

@login_required
def inicio_institucional(request):

    if request.user.tipo_conta != request.user.TipoConta.INSTITUCIONAL:
        messages.error(
            request,
            "Esta área é exclusiva para contas institucionais."
        )
        return redirect("login")

    instituicao_id = request.session.get("instituicao_id")

    if not instituicao_id:
        return redirect("selecionar_instituicao")

    vinculo = VinculoInstituicao.objects.filter(
        usuario=request.user,
        instituicao_id=instituicao_id,
        ativo=True,
        instituicao__ativa=True,
    ).select_related("instituicao").first()

    if vinculo is None:
        request.session.pop("instituicao_id", None)
        messages.error(
            request,
            "Seu vínculo com a instituição não está mais ativo."
        )
        return redirect("selecionar_instituicao")

    return render(
        request,
        "institucional/inicio.html",
        {
            "instituicao": vinculo.instituicao,
            "vinculo": vinculo,
        }
    )

@login_required
def inicio_responsavel(request):

    if request.user.tipo_conta != request.user.TipoConta.RESPONSAVEL:
        messages.error(
            request,
            "Esta área é exclusiva para contas de responsáveis."
        )
        return redirect("login")

    responsavel = Responsavel.objects.filter(
        usuario=request.user,
        ativo=True,
    ).first()

    if responsavel is None:
        messages.error(
            request,
            "Seu cadastro de responsável não está ativo."
        )
        return redirect("login")

    return render(
        request,
        "responsavel/inicio.html",
        {"responsavel": responsavel}
    )
