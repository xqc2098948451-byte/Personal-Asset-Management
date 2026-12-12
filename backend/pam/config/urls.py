"""Anonymous liveness, authentication shell and authorized strategy routes."""

from django.urls import include, path
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from pam.authentication import views
from pam.strategy.api import capital_status


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def alive(request):
    response = Response({"status": "alive"})
    response["Cache-Control"] = "no-store"
    return response


urlpatterns = [
    path("api/v1/", include("pam.api.urls")),
    path("api/v1/", include("pam.accounts.api")),
    path("api/v1/strategy/capital/", capital_status),
    path("api/v1/strategies/", include("pam.strategy.api")),
    path("alive/", alive, name="alive"),
    path("auth/csrf/", views.csrf, name="csrf"),
    path("auth/login/", views.login, name="login"),
    path("auth/logout/", views.logout, name="logout"),
    path("auth/session/", views.session, name="session"),
]
