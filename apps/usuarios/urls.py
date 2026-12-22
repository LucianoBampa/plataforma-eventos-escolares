from django.urls import path
from django.contrib.auth import views as auth_views

from .views import (
    LoginViewPersonalizado,
    selecionar_instituicao,
    inicio_institucional,
    inicio_responsavel,
)

urlpatterns = [
    path(
        "login/",
        LoginViewPersonalizado.as_view(),
        name="login"
    ),
    path(
        "logout/",
        auth_views.LogoutView.as_view(),
        name="logout"
    ),
    path(
        "selecionar-instituicao/",
        selecionar_instituicao,
        name="selecionar_instituicao"
    ),
    path(
        "inicio/",
        inicio_institucional,
        name="inicio_institucional"
    ),
    path(
        "inicio-responsavel/",
        inicio_responsavel,
        name="inicio_responsavel"
    ),
]