from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from aidovox.app import create_app
from aidovox.auth import SESSION_COOKIE, create_recovery_token
from aidovox.config import Settings

ADMIN_USERNAME = "test-admin"
ADMIN_PASSWORD = "synthetic-admin-password"
USER_USERNAME = "test-user"
USER_PASSWORD = "synthetic-user-password"


def test_bootstrap_login_csrf_and_logout(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path))
    with TestClient(app, client=("127.0.0.1", 53000)) as client:
        token = app.state.auth.bootstrap_path.read_text()
        response = client.post(
            "/auth/bootstrap",
            json={
                "setup_token": token,
                "username": ADMIN_USERNAME,
                "password": ADMIN_PASSWORD,
                "registration_mode": "closed",
            },
        )
        assert response.status_code == 201
        assert not app.state.auth.bootstrap_path.exists()
        assert client.get("/auth/bootstrap/status").json() == {
            "required": False,
            "registration_mode": "closed",
        }

        login = client.post(
            "/auth/login", json={"username": ADMIN_USERNAME, "password": ADMIN_PASSWORD}
        )
        assert login.status_code == 200
        csrf_token = login.json()["csrf_token"]
        assert client.cookies.get(SESSION_COOKIE)
        assert client.get("/auth/me").json()["account"]["role"] == "administrator"

        assert client.post("/auth/logout").status_code == 403
        assert client.post("/auth/logout", headers={"X-CSRF-Token": csrf_token}).status_code == 204
        assert client.get("/auth/me").status_code == 401


def test_registration_requires_approval_and_disable_revokes_session(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path))
    with TestClient(app, client=("127.0.0.1", 53001)) as client:
        _bootstrap(client, app, registration_mode="admin_approval")
        admin_login = client.post(
            "/auth/login", json={"username": ADMIN_USERNAME, "password": ADMIN_PASSWORD}
        ).json()
        admin_cookie = client.cookies.get(SESSION_COOKIE)
        assert admin_cookie
        client.cookies.clear()

        registration = client.post(
            "/auth/register", json={"username": USER_USERNAME, "password": USER_PASSWORD}
        )
        assert registration.status_code == 202
        user_id = registration.json()["account_id"]
        assert (
            client.post(
                "/auth/login", json={"username": USER_USERNAME, "password": USER_PASSWORD}
            ).status_code
            == 403
        )

        admin_headers = {
            "Cookie": f"{SESSION_COOKIE}={admin_cookie}",
            "X-CSRF-Token": admin_login["csrf_token"],
        }
        assert (
            client.patch(
                f"/auth/admin/users/{user_id}",
                json={"status": "active"},
                headers=admin_headers,
            ).status_code
            == 204
        )

        user_login = client.post(
            "/auth/login", json={"username": USER_USERNAME, "password": USER_PASSWORD}
        )
        assert user_login.status_code == 200
        user_cookie = client.cookies.get(SESSION_COOKIE)
        assert user_cookie
        user_session_id = client.get("/auth/sessions").json()[0]["id"]
        client.cookies.clear()

        assert (
            client.delete(f"/auth/sessions/{user_session_id}", headers=admin_headers).status_code
            == 404
        )
        assert (
            client.patch(
                f"/auth/admin/users/{user_id}",
                json={"status": "disabled"},
                headers=admin_headers,
            ).status_code
            == 204
        )
        assert (
            client.get(
                "/auth/me", headers={"Cookie": f"{SESSION_COOKIE}={user_cookie}"}
            ).status_code
            == 401
        )
        assert (
            client.request(
                "DELETE",
                f"/auth/admin/users/{user_id}",
                json={"confirm_username": "wrong-user"},
                headers=admin_headers,
            ).status_code
            == 409
        )
        assert (
            client.request(
                "DELETE",
                f"/auth/admin/users/{user_id}",
                json={"confirm_username": USER_USERNAME},
                headers=admin_headers,
            ).status_code
            == 204
        )


def test_api_key_is_shown_once_hashed_and_revoked_immediately(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path))
    with TestClient(app, client=("127.0.0.1", 53002)) as client:
        _bootstrap(client, app)
        login = client.post(
            "/auth/login", json={"username": ADMIN_USERNAME, "password": ADMIN_PASSWORD}
        ).json()
        create = client.post(
            "/auth/admin/api-keys",
            json={"name": "test client", "scopes": ["tasks:read"]},
            headers={"X-CSRF-Token": login["csrf_token"]},
        )
        assert create.status_code == 201
        raw_key = create.json()["token"]
        key_id = create.json()["id"]
        stored = app.state.database.connection.execute(
            "SELECT token_hash FROM api_keys WHERE id = ?", (key_id,)
        ).fetchone()[0]
        assert raw_key not in stored

        listing = client.get("/auth/admin/api-keys").json()
        assert "token" not in listing[0]

        client.cookies.clear()
        bearer = {"Authorization": f"Bearer {raw_key}"}
        assert client.get("/auth/me", headers=bearer).json()["auth_kind"] == "api_key"

        admin_login = client.post(
            "/auth/login", json={"username": ADMIN_USERNAME, "password": ADMIN_PASSWORD}
        ).json()
        assert (
            client.delete(
                f"/auth/admin/api-keys/{key_id}",
                headers={"X-CSRF-Token": admin_login["csrf_token"]},
            ).status_code
            == 204
        )
        client.cookies.clear()
        assert client.get("/auth/me", headers=bearer).status_code == 401


def test_recovery_revokes_sessions_and_api_keys(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    app = create_app(settings)
    with TestClient(app, client=("127.0.0.1", 53003)) as client:
        _bootstrap(client, app)
        login = client.post(
            "/auth/login", json={"username": ADMIN_USERNAME, "password": ADMIN_PASSWORD}
        ).json()
        key_response = client.post(
            "/auth/admin/api-keys",
            json={"name": "recovery test", "scopes": ["calls:start"]},
            headers={"X-CSRF-Token": login["csrf_token"]},
        ).json()
        old_cookie = client.cookies.get(SESSION_COOKIE)
        recovery_token = create_recovery_token(app.state.database, settings.secret_dir)

        assert (
            client.post(
                "/auth/recovery",
                json={
                    "recovery_token": recovery_token,
                    "new_password": "replacement-admin-password",
                },
            ).status_code
            == 204
        )
        assert not app.state.auth.recovery_path.exists()
        client.cookies.clear()
        assert (
            client.get("/auth/me", headers={"Cookie": f"{SESSION_COOKIE}={old_cookie}"}).status_code
            == 401
        )
        assert (
            client.get(
                "/auth/me", headers={"Authorization": f"Bearer {key_response['token']}"}
            ).status_code
            == 401
        )
        assert (
            client.post(
                "/auth/login",
                json={"username": ADMIN_USERNAME, "password": "replacement-admin-password"},
            ).status_code
            == 200
        )


def test_first_run_refuses_non_loopback_bind(tmp_path: Path) -> None:
    settings = _settings(tmp_path, web_bind="0.0.0.0")
    with pytest.raises(RuntimeError, match="loopback"), TestClient(create_app(settings)):
        pass


def test_bootstrap_endpoint_refuses_non_loopback_client(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path))
    with TestClient(app, client=("203.0.113.10", 53004)) as client:
        token = app.state.auth.bootstrap_path.read_text()
        response = client.post(
            "/auth/bootstrap",
            json={
                "setup_token": token,
                "username": ADMIN_USERNAME,
                "password": ADMIN_PASSWORD,
            },
        )
        assert response.status_code == 403
        assert not app.state.auth.has_administrator()


def test_trusted_loopback_publish_allows_container_bootstrap(tmp_path: Path) -> None:
    settings = _settings(tmp_path, web_bind="0.0.0.0", trust_loopback_publish=True)
    app = create_app(settings)
    with TestClient(app, client=("172.18.0.1", 53005)) as client:
        _bootstrap(client, app)
        assert app.state.auth.has_administrator()


def _settings(
    tmp_path: Path,
    *,
    web_bind: str = "127.0.0.1",
    trust_loopback_publish: bool = False,
) -> Settings:
    data_dir = tmp_path / "instance"
    return Settings(
        data_dir=data_dir,
        secret_dir=data_dir / "secrets",
        artifact_dir=data_dir / "artifacts",
        web_bind=web_bind,
        trust_loopback_publish=trust_loopback_publish,
    )


def _bootstrap(
    client: TestClient,
    app: object,
    *,
    registration_mode: str = "closed",
) -> None:
    token = app.state.auth.bootstrap_path.read_text()
    response = client.post(
        "/auth/bootstrap",
        json={
            "setup_token": token,
            "username": ADMIN_USERNAME,
            "password": ADMIN_PASSWORD,
            "registration_mode": registration_mode,
        },
    )
    assert response.status_code == 201
