"""Test-only protected views; no demonstration API is installed in production."""

from django.urls import path
from rest_framework.decorators import api_view
from rest_framework.response import Response

from pam.config.urls import urlpatterns as production_urls
from django.contrib.sessions.models import Session
from django.db import connection
from django.http import JsonResponse
import sqlite3

held_writers = []


@api_view(["GET", "POST", "PUT", "PATCH", "DELETE"])
def protected(request):
    return Response({"allowed": True})


urlpatterns = [*production_urls, path("api/v1/protected/", protected)]


def revoke_during_request(request):
    Session.objects.all().delete()
    return JsonResponse({"allowed": True})


def lock_during_request(request):
    with connection.cursor() as cursor:
        cursor.execute("PRAGMA busy_timeout=50")
    writer = sqlite3.connect(connection.settings_dict["NAME"])
    writer.execute("BEGIN IMMEDIATE")
    held_writers.append(writer)
    return JsonResponse({"allowed": True})


urlpatterns += [path("api/v1/revoke-during-request/", revoke_during_request),
                path("api/v1/lock-during-request/", lock_during_request)]
