"""Loopback-only Waitress integration against the migrated SQLite file."""

import socket
import threading

import httpx
import pytest
from waitress import create_server
from waitress.wasyncore import close_all


@pytest.mark.django_db(transaction=True)
def test_authentication_over_real_waitress_http(owner, caplog):
    from pam.config.wsgi import application

    server = create_server(application, host="127.0.0.1", port=0, threads=2)
    port = int(server.effective_port)
    runner = threading.Thread(target=server.run, daemon=True)
    runner.start()
    password = "Test-only owner passphrase 920!"
    try:
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=10) as client:
            assert client.get("/alive/").json() == {"status": "alive"}
            credentials = {"username": "owner", "password": password}
            assert client.post("/auth/login/", json=credentials).json()["code"] == "CSRF_FAILED"
            token = client.get("/auth/csrf/").json()["csrfToken"]
            response = client.post("/auth/login/", json=credentials, headers={"X-CSRFToken": token})
            assert response.status_code == 200 and response.json() == {"authenticated": True}
            assert "HttpOnly" in response.headers["set-cookie"]
            assert "SameSite=Lax" in response.headers["set-cookie"]
            assert client.get("/auth/session/").status_code == 200
            assert client.post("/auth/logout/").json()["code"] == "CSRF_FAILED"
            token = client.get("/auth/csrf/").json()["csrfToken"]
            assert client.post("/auth/logout/", headers={"X-CSRFToken": token}).status_code == 200
            response = client.get("/auth/session/")
            assert response.status_code == 403 and response.json()["code"] == "AUTH_REQUIRED"
            assert response.headers["cache-control"] == "no-store"
            assert response.headers["x-frame-options"] == "DENY"
            assert "access-control-allow-origin" not in response.headers
        assert password not in caplog.text
        assert owner.password not in caplog.text
    finally:
        server.close()
        close_all(map=server._map)
        runner.join(timeout=5)
    assert not runner.is_alive()
    with socket.socket() as probe:
        assert probe.connect_ex(("127.0.0.1", port)) != 0
