"""WU-001 only: the public smoke route must reveal no application state."""

import pytest


def test_alive_returns_only_a_constant_signal(client):
    response = client.get("/alive/")
    assert response.status_code == 200
    assert response.json() == {"status": "alive"}
    assert response["Content-Type"] == "application/json"
    assert response["Cache-Control"] == "no-store"


@pytest.mark.parametrize("method", ["post", "put", "patch", "delete"])
def test_alive_rejects_mutation(client, method):
    assert getattr(client, method)("/alive/").status_code == 405


def test_unknown_route_does_not_disclose_debug_details(client):
    response = client.get("/not-a-route/")
    assert response.status_code == 404
    assert b"SECRET_KEY" not in response.content
    assert b"Traceback" not in response.content


def test_non_loopback_host_is_rejected(client):
    assert client.get("/alive/", HTTP_HOST="outside.invalid").status_code == 400
