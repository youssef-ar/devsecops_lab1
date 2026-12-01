import os
import sys
import tempfile

os.environ["DATABASE_PATH"] = os.path.join(tempfile.mkdtemp(), "test.db")
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import pytest  # noqa: E402

from app import app  # noqa: E402


@pytest.fixture
def client():
    app.config["TESTING"] = True
    return app.test_client()


def test_health(client):
    assert client.get("/health").get_json() == {"status": "ok"}


def test_index(client):
    assert b"DevSecOps" in client.get("/").data


def test_users_found(client):
    assert b"Alice" in client.get("/users?name=Alice").data


def test_users_sql_injection_returns_nothing(client):
    body = client.get("/users", query_string={"name": "' OR '1'='1"}).data
    assert b"Alice" not in body and b"Bob" not in body


def test_users_xss_is_escaped(client):
    body = client.get("/users", query_string={"name": "<script>alert(1)</script>"}).data
    assert b"<script>" not in body


def test_diagnostics_rejects_arbitrary_command(client):
    assert client.get("/diagnostics", query_string={"command": "id; cat /etc/passwd"}).status_code == 400


def test_security_headers(client):
    assert client.get("/health").headers["X-Content-Type-Options"] == "nosniff"


def test_search_sql_injection_returns_nothing(client):
    body = client.get("/search", query_string={"name": "' OR '1'='1"}).data
    assert b"Alice" not in body and b"Bob" not in body


def test_run_route_removed(client):
    assert client.get("/run", query_string={"cmd": "id"}).status_code == 404
