from __future__ import annotations

import base64
import hashlib
import hmac
import ipaddress
import json
import logging
import os
import secrets
import sqlite3
import threading
import time
import uuid
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from pydantic import BaseModel, Field, field_validator

from .storage.database import Database
from .storage.filesystem import PRIVATE_FILE_MODE, ensure_private_file

LOGGER = logging.getLogger(__name__)
SESSION_COOKIE = "aidovox_session"
SESSION_LIFETIME = timedelta(days=30)
PASSWORD_MIN_LENGTH = 12
API_KEY_SCOPES = frozenset(
    {
        "tasks:read",
        "tasks:write",
        "calls:start",
        "calls:control",
        "reports:read",
    }
)


def utc_now() -> datetime:
    return datetime.now(UTC)


def timestamp(value: datetime | None = None) -> str:
    return (value or utc_now()).isoformat(timespec="seconds")


def normalize_username(username: str) -> str:
    return username.strip().casefold()


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(
        password.encode(), salt=salt, n=32768, r=8, p=1, maxmem=64 * 1024 * 1024
    )
    encoded_salt = base64.urlsafe_b64encode(salt).decode()
    encoded_digest = base64.urlsafe_b64encode(digest).decode()
    return f"scrypt$32768$8$1${encoded_salt}${encoded_digest}"


DUMMY_PASSWORD_HASH = hash_password("not-a-user-password")


def verify_password(password: str, encoded: str) -> bool:
    try:
        algorithm, raw_n, raw_r, raw_p, raw_salt, raw_digest = encoded.split("$")
        if algorithm != "scrypt":
            return False
        salt = base64.urlsafe_b64decode(raw_salt)
        expected = base64.urlsafe_b64decode(raw_digest)
        actual = hashlib.scrypt(
            password.encode(),
            salt=salt,
            n=int(raw_n),
            r=int(raw_r),
            p=int(raw_p),
            maxmem=64 * 1024 * 1024,
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(actual, expected)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def is_loopback_client(request: Request) -> bool:
    if request.client is None:
        return False
    try:
        return ipaddress.ip_address(request.client.host).is_loopback
    except ValueError:
        return False


def is_loopback_bind(host: str) -> bool:
    if host.casefold() == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _write_secret(path: Path, value: str) -> None:
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, PRIVATE_FILE_MODE)
    try:
        os.write(descriptor, value.encode())
    finally:
        os.close(descriptor)
    ensure_private_file(path)


@dataclass(frozen=True, slots=True)
class Principal:
    account_id: str
    username: str
    role: str
    auth_kind: Literal["session", "api_key"]
    scopes: frozenset[str]
    api_key_id: str | None = None
    session_id: str | None = None
    csrf_token: str | None = None


class Credentials(BaseModel):
    username: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=PASSWORD_MIN_LENGTH, max_length=1024)

    @field_validator("username")
    @classmethod
    def username_must_have_visible_characters(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("username cannot be blank")
        return cleaned


class BootstrapRequest(Credentials):
    setup_token: str = Field(min_length=20, max_length=512)
    registration_mode: Literal["closed", "admin_approval"] = "closed"


class RegistrationModeRequest(BaseModel):
    registration_mode: Literal["closed", "admin_approval"]


class AccountStatusRequest(BaseModel):
    status: Literal["active", "disabled"]


class AccountDeleteRequest(BaseModel):
    confirm_username: str = Field(min_length=1, max_length=128)


class ApiKeyRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    scopes: list[str] = Field(min_length=1)
    expires_in_days: int | None = Field(default=None, ge=1, le=3650)

    @field_validator("name")
    @classmethod
    def name_must_have_visible_characters(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("name cannot be blank")
        return cleaned

    @field_validator("scopes")
    @classmethod
    def scopes_must_be_known(cls, value: list[str]) -> list[str]:
        unique = sorted(set(value))
        unknown = set(unique) - API_KEY_SCOPES
        if unknown:
            raise ValueError(f"unknown API key scopes: {', '.join(sorted(unknown))}")
        return unique


class RecoveryRequest(BaseModel):
    recovery_token: str = Field(min_length=20, max_length=512)
    new_password: str = Field(min_length=PASSWORD_MIN_LENGTH, max_length=1024)


class LoginRateLimiter:
    def __init__(self, *, attempts: int = 5, window_seconds: int = 60) -> None:
        self.attempts = attempts
        self.window_seconds = window_seconds
        self._failures: defaultdict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def reject_if_limited(self, key: str) -> None:
        now = time.monotonic()
        with self._lock:
            failures = self._failures[key]
            while failures and now - failures[0] >= self.window_seconds:
                failures.popleft()
            if len(failures) >= self.attempts:
                raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many login attempts")

    def failed(self, key: str) -> None:
        with self._lock:
            self._failures[key].append(time.monotonic())

    def succeeded(self, key: str) -> None:
        with self._lock:
            self._failures.pop(key, None)


class AuthService:
    def __init__(
        self,
        database: Database,
        secret_dir: Path,
        web_bind: str,
        *,
        trust_loopback_publish: bool = False,
    ) -> None:
        self.database = database
        self.secret_dir = secret_dir
        self.web_bind = web_bind
        self.trust_loopback_publish = trust_loopback_publish
        self.bootstrap_path = secret_dir / "bootstrap.token"
        self.recovery_path = secret_dir / "recovery.token"
        self._bootstrap_lock = threading.Lock()
        self.login_limiter = LoginRateLimiter()

    def initialize(self) -> None:
        if self.has_administrator():
            self.bootstrap_path.unlink(missing_ok=True)
            return
        if not is_loopback_bind(self.web_bind) and not self.trust_loopback_publish:
            raise RuntimeError("First-run bootstrap requires AIDOVOX_WEB_BIND to be loopback")
        token = self._ensure_bootstrap_token()
        LOGGER.warning("First-run setup token: %s", token)

    def has_administrator(self) -> bool:
        row = self.database.connection.execute(
            "SELECT 1 FROM accounts WHERE role = 'administrator' LIMIT 1"
        ).fetchone()
        return row is not None

    def bootstrap(self, request: BootstrapRequest) -> dict[str, str]:
        with self._bootstrap_lock:
            if self.has_administrator():
                raise HTTPException(status.HTTP_409_CONFLICT, "Bootstrap is already complete")
            if not self.bootstrap_path.exists():
                raise HTTPException(status.HTTP_409_CONFLICT, "Bootstrap token is unavailable")
            expected = self.bootstrap_path.read_text()
            if not hmac.compare_digest(request.setup_token, expected):
                raise HTTPException(status.HTTP_403_FORBIDDEN, "Invalid setup token")

            account_id = str(uuid.uuid4())
            now = timestamp()
            try:
                with self.database.transaction() as connection:
                    connection.execute(
                        """
                        INSERT INTO accounts(
                            id, username, username_normalized, password_hash,
                            role, status, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, 'administrator', 'active', ?, ?)
                        """,
                        (
                            account_id,
                            request.username,
                            normalize_username(request.username),
                            hash_password(request.password),
                            now,
                            now,
                        ),
                    )
                    connection.execute(
                        "UPDATE instance_metadata SET value = ?, updated_at = ? WHERE key = ?",
                        (request.registration_mode, now, "registration_mode"),
                    )
            except sqlite3.IntegrityError as error:
                raise HTTPException(status.HTTP_409_CONFLICT, "Username is unavailable") from error
            self.bootstrap_path.unlink(missing_ok=True)
            return {"account_id": account_id, "status": "active"}

    def register(self, credentials: Credentials) -> dict[str, str]:
        if self.registration_mode() != "admin_approval":
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Registration is closed")
        account_id = str(uuid.uuid4())
        now = timestamp()
        try:
            with self.database.transaction() as connection:
                connection.execute(
                    """
                    INSERT INTO accounts(
                        id, username, username_normalized, password_hash,
                        role, status, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, 'user', 'pending', ?, ?)
                    """,
                    (
                        account_id,
                        credentials.username,
                        normalize_username(credentials.username),
                        hash_password(credentials.password),
                        now,
                        now,
                    ),
                )
        except sqlite3.IntegrityError as error:
            raise HTTPException(status.HTTP_409_CONFLICT, "Username is unavailable") from error
        return {"account_id": account_id, "status": "pending"}

    def login(self, credentials: Credentials, client_key: str) -> tuple[dict[str, object], str]:
        limiter_key = f"{client_key}:{normalize_username(credentials.username)}"
        self.login_limiter.reject_if_limited(limiter_key)
        row = self.database.connection.execute(
            "SELECT * FROM accounts WHERE username_normalized = ?",
            (normalize_username(credentials.username),),
        ).fetchone()
        password_hash = row["password_hash"] if row is not None else DUMMY_PASSWORD_HASH
        password_is_valid = verify_password(credentials.password, password_hash)
        if row is None or not password_is_valid:
            self.login_limiter.failed(limiter_key)
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid credentials")
        if row["status"] != "active":
            self.login_limiter.failed(limiter_key)
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Account is not active")

        self.login_limiter.succeeded(limiter_key)
        session_id = str(uuid.uuid4())
        raw_token = secrets.token_urlsafe(32)
        csrf_token = secrets.token_urlsafe(24)
        now = utc_now()
        with self.database.transaction() as connection:
            connection.execute(
                """
                INSERT INTO web_sessions(
                    id, account_id, token_hash, csrf_token, expires_at,
                    created_at, last_used_at, revoked_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, NULL)
                """,
                (
                    session_id,
                    row["id"],
                    token_hash(raw_token),
                    csrf_token,
                    timestamp(now + SESSION_LIFETIME),
                    timestamp(now),
                    timestamp(now),
                ),
            )
        return self._account_payload(row, csrf_token=csrf_token), raw_token

    def authenticate(self, request: Request) -> Principal:
        raw_session = request.cookies.get(SESSION_COOKIE)
        if raw_session:
            principal = self._authenticate_session(raw_session)
            if principal is not None:
                return principal

        authorization = request.headers.get("authorization", "")
        scheme, _, raw_key = authorization.partition(" ")
        if scheme.casefold() == "bearer" and raw_key:
            principal = self._authenticate_api_key(raw_key)
            if principal is not None:
                return principal
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Authentication required")

    def require_web_administrator(self, request: Request) -> Principal:
        principal = self.authenticate(request)
        if principal.auth_kind != "session" or principal.role != "administrator":
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Administrator session required")
        return principal

    def require_csrf(self, principal: Principal, supplied: str | None) -> None:
        if principal.auth_kind != "session" or not supplied or not principal.csrf_token:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Valid CSRF token required")
        if not hmac.compare_digest(supplied, principal.csrf_token):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Valid CSRF token required")

    @staticmethod
    def require_scope(principal: Principal, required_scope: str) -> None:
        if principal.auth_kind == "api_key" and required_scope not in principal.scopes:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "API key scope is insufficient")

    def registration_mode(self) -> str:
        row = self.database.connection.execute(
            "SELECT value FROM instance_metadata WHERE key = 'registration_mode'"
        ).fetchone()
        return row[0] if row else "closed"

    def set_registration_mode(self, mode: str) -> None:
        with self.database.transaction() as connection:
            connection.execute(
                "UPDATE instance_metadata SET value = ?, updated_at = ? WHERE key = ?",
                (mode, timestamp(), "registration_mode"),
            )

    def list_accounts(self) -> list[dict[str, str]]:
        rows = self.database.connection.execute(
            """
            SELECT id, username, role, status, created_at, updated_at
            FROM accounts ORDER BY created_at
            """
        ).fetchall()
        return [dict(row) for row in rows]

    def set_account_status(self, account_id: str, new_status: str) -> None:
        row = self.database.connection.execute(
            "SELECT role FROM accounts WHERE id = ?", (account_id,)
        ).fetchone()
        if row is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Account not found")
        if row["role"] == "administrator":
            raise HTTPException(status.HTTP_409_CONFLICT, "Administrator cannot be disabled")
        now = timestamp()
        with self.database.transaction() as connection:
            connection.execute(
                "UPDATE accounts SET status = ?, updated_at = ? WHERE id = ?",
                (new_status, now, account_id),
            )
            connection.execute(
                """
                UPDATE web_sessions SET revoked_at = ?
                WHERE account_id = ? AND revoked_at IS NULL
                """,
                (now, account_id),
            )

    def delete_account(self, account_id: str, confirm_username: str) -> None:
        row = self.database.connection.execute(
            "SELECT username, role FROM accounts WHERE id = ?", (account_id,)
        ).fetchone()
        if row is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Account not found")
        if row["role"] == "administrator":
            raise HTTPException(status.HTTP_409_CONFLICT, "Administrator cannot be deleted")
        if not hmac.compare_digest(row["username"], confirm_username):
            raise HTTPException(status.HTTP_409_CONFLICT, "Username confirmation does not match")
        with self.database.transaction() as connection:
            connection.execute("DELETE FROM accounts WHERE id = ?", (account_id,))

    def list_sessions(self, account_id: str) -> list[dict[str, object]]:
        rows = self.database.connection.execute(
            """
            SELECT id, created_at, last_used_at, expires_at, revoked_at
            FROM web_sessions WHERE account_id = ? ORDER BY created_at DESC
            """,
            (account_id,),
        ).fetchall()
        return [dict(row) for row in rows]

    def revoke_session(self, account_id: str, session_id: str) -> None:
        now = timestamp()
        with self.database.transaction() as connection:
            cursor = connection.execute(
                """
                UPDATE web_sessions SET revoked_at = ?
                WHERE id = ? AND account_id = ? AND revoked_at IS NULL
                """,
                (now, session_id, account_id),
            )
        if cursor.rowcount == 0:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Active session not found")

    def create_api_key(
        self, account_id: str, request: ApiKeyRequest
    ) -> tuple[dict[str, object], str]:
        key_id = str(uuid.uuid4())
        prefix = secrets.token_hex(4)
        raw_key = f"av_{prefix}_{secrets.token_urlsafe(32)}"
        now = utc_now()
        expires_at = (
            timestamp(now + timedelta(days=request.expires_in_days))
            if request.expires_in_days
            else None
        )
        with self.database.transaction() as connection:
            connection.execute(
                """
                INSERT INTO api_keys(
                    id, account_id, name, prefix, token_hash, scopes,
                    expires_at, created_at, last_used_at, revoked_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL)
                """,
                (
                    key_id,
                    account_id,
                    request.name,
                    prefix,
                    token_hash(raw_key),
                    json.dumps(request.scopes),
                    expires_at,
                    timestamp(now),
                ),
            )
        return (
            {
                "id": key_id,
                "name": request.name,
                "prefix": prefix,
                "scopes": request.scopes,
                "expires_at": expires_at,
                "created_at": timestamp(now),
            },
            raw_key,
        )

    def list_api_keys(self, account_id: str) -> list[dict[str, object]]:
        rows = self.database.connection.execute(
            """
            SELECT id, name, prefix, scopes, expires_at, created_at, last_used_at, revoked_at
            FROM api_keys WHERE account_id = ? ORDER BY created_at DESC
            """,
            (account_id,),
        ).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item["scopes"] = json.loads(item["scopes"])
            result.append(item)
        return result

    def revoke_api_key(self, account_id: str, key_id: str) -> None:
        with self.database.transaction() as connection:
            cursor = connection.execute(
                """
                UPDATE api_keys SET revoked_at = ?
                WHERE id = ? AND account_id = ? AND revoked_at IS NULL
                """,
                (timestamp(), key_id, account_id),
            )
        if cursor.rowcount == 0:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Active API key not found")

    def recover_administrator(self, request: RecoveryRequest) -> None:
        with self._bootstrap_lock:
            if not self.recovery_path.exists():
                raise HTTPException(status.HTTP_409_CONFLICT, "Recovery token is unavailable")
            expected = self.recovery_path.read_text()
            if not hmac.compare_digest(request.recovery_token, expected):
                raise HTTPException(status.HTTP_403_FORBIDDEN, "Invalid recovery token")
            now = timestamp()
            with self.database.transaction() as connection:
                admin = connection.execute(
                    "SELECT id FROM accounts WHERE role = 'administrator'"
                ).fetchone()
                if admin is None:
                    raise HTTPException(status.HTTP_409_CONFLICT, "Administrator is not configured")
                connection.execute(
                    "UPDATE accounts SET password_hash = ?, updated_at = ? WHERE id = ?",
                    (hash_password(request.new_password), now, admin["id"]),
                )
                connection.execute(
                    "UPDATE web_sessions SET revoked_at = ? WHERE revoked_at IS NULL", (now,)
                )
                connection.execute(
                    "UPDATE api_keys SET revoked_at = ? WHERE revoked_at IS NULL", (now,)
                )
            self.recovery_path.unlink(missing_ok=True)

    def _ensure_bootstrap_token(self) -> str:
        if self.bootstrap_path.exists():
            ensure_private_file(self.bootstrap_path)
            return self.bootstrap_path.read_text()
        token = secrets.token_urlsafe(32)
        try:
            _write_secret(self.bootstrap_path, token)
        except FileExistsError:
            return self.bootstrap_path.read_text()
        return token

    def _authenticate_session(self, raw_token: str) -> Principal | None:
        row = self.database.connection.execute(
            """
            SELECT s.id AS session_id, s.csrf_token, s.expires_at,
                   a.id AS account_id, a.username, a.role, a.status
            FROM web_sessions s
            JOIN accounts a ON a.id = s.account_id
            WHERE s.token_hash = ? AND s.revoked_at IS NULL
            """,
            (token_hash(raw_token),),
        ).fetchone()
        if row is None or row["status"] != "active":
            return None
        if datetime.fromisoformat(row["expires_at"]) <= utc_now():
            return None
        with self.database.transaction() as connection:
            connection.execute(
                "UPDATE web_sessions SET last_used_at = ? WHERE id = ?",
                (timestamp(), row["session_id"]),
            )
        return Principal(
            account_id=row["account_id"],
            username=row["username"],
            role=row["role"],
            auth_kind="session",
            scopes=frozenset(),
            session_id=row["session_id"],
            csrf_token=row["csrf_token"],
        )

    def _authenticate_api_key(self, raw_key: str) -> Principal | None:
        row = self.database.connection.execute(
            """
            SELECT k.id AS key_id, k.scopes, k.expires_at,
                   a.id AS account_id, a.username, a.role, a.status
            FROM api_keys k
            JOIN accounts a ON a.id = k.account_id
            WHERE k.token_hash = ? AND k.revoked_at IS NULL
            """,
            (token_hash(raw_key),),
        ).fetchone()
        if row is None or row["status"] != "active":
            return None
        if row["expires_at"] and datetime.fromisoformat(row["expires_at"]) <= utc_now():
            return None
        with self.database.transaction() as connection:
            connection.execute(
                "UPDATE api_keys SET last_used_at = ? WHERE id = ?", (timestamp(), row["key_id"])
            )
        return Principal(
            account_id=row["account_id"],
            username=row["username"],
            role=row["role"],
            auth_kind="api_key",
            scopes=frozenset(json.loads(row["scopes"])),
            api_key_id=row["key_id"],
        )

    @staticmethod
    def _account_payload(row: object, csrf_token: str | None = None) -> dict[str, object]:
        payload: dict[str, object] = {
            "account": {
                "id": row["id"],
                "username": row["username"],
                "role": row["role"],
                "status": row["status"],
            }
        }
        if csrf_token:
            payload["csrf_token"] = csrf_token
        return payload


async def get_auth_service(request: Request) -> AuthService:
    return request.app.state.auth


async def get_principal(
    request: Request, service: Annotated[AuthService, Depends(get_auth_service)]
) -> Principal:
    return service.authenticate(request)


async def get_web_administrator(
    request: Request, service: Annotated[AuthService, Depends(get_auth_service)]
) -> Principal:
    return service.require_web_administrator(request)


def build_auth_router() -> APIRouter:
    router = APIRouter(prefix="/auth", tags=["authentication"])

    @router.get("/bootstrap/status")
    async def bootstrap_status(
        service: Annotated[AuthService, Depends(get_auth_service)],
    ) -> dict[str, object]:
        return {
            "required": not service.has_administrator(),
            "registration_mode": service.registration_mode(),
        }

    @router.post("/bootstrap", status_code=status.HTTP_201_CREATED)
    async def bootstrap(
        payload: BootstrapRequest,
        request: Request,
        service: Annotated[AuthService, Depends(get_auth_service)],
    ) -> dict[str, str]:
        if not is_loopback_client(request) and not service.trust_loopback_publish:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Bootstrap requires a loopback client")
        return service.bootstrap(payload)

    @router.post("/register", status_code=status.HTTP_202_ACCEPTED)
    async def register(
        payload: Credentials, service: Annotated[AuthService, Depends(get_auth_service)]
    ) -> dict[str, str]:
        return service.register(payload)

    @router.post("/login")
    async def login(
        payload: Credentials,
        request: Request,
        response: Response,
        service: Annotated[AuthService, Depends(get_auth_service)],
    ) -> dict[str, object]:
        client_key = request.client.host if request.client else "unknown"
        result, raw_token = service.login(payload, client_key)
        response.set_cookie(
            SESSION_COOKIE,
            raw_token,
            httponly=True,
            secure=request.url.scheme == "https",
            samesite="strict",
            max_age=int(SESSION_LIFETIME.total_seconds()),
            path="/",
        )
        return result

    @router.get("/me")
    async def me(
        principal: Annotated[Principal, Depends(get_principal)],
    ) -> dict[str, object]:
        payload: dict[str, object] = {
            "account": {
                "id": principal.account_id,
                "username": principal.username,
                "role": principal.role,
            },
            "auth_kind": principal.auth_kind,
            "scopes": sorted(principal.scopes),
        }
        if principal.csrf_token:
            payload["csrf_token"] = principal.csrf_token
        return payload

    @router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
    async def logout(
        response: Response,
        principal: Annotated[Principal, Depends(get_principal)],
        service: Annotated[AuthService, Depends(get_auth_service)],
        csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
    ) -> None:
        service.require_csrf(principal, csrf_token)
        if principal.session_id:
            service.revoke_session(principal.account_id, principal.session_id)
        response.delete_cookie(SESSION_COOKIE, path="/")

    @router.get("/sessions")
    async def sessions(
        principal: Annotated[Principal, Depends(get_principal)],
        service: Annotated[AuthService, Depends(get_auth_service)],
    ) -> list[dict[str, object]]:
        if principal.auth_kind != "session":
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Web session required")
        return service.list_sessions(principal.account_id)

    @router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
    async def revoke_session(
        session_id: str,
        principal: Annotated[Principal, Depends(get_principal)],
        service: Annotated[AuthService, Depends(get_auth_service)],
        csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
    ) -> None:
        service.require_csrf(principal, csrf_token)
        service.revoke_session(principal.account_id, session_id)

    @router.get("/admin/users")
    async def users(
        _: Annotated[Principal, Depends(get_web_administrator)],
        service: Annotated[AuthService, Depends(get_auth_service)],
    ) -> list[dict[str, str]]:
        return service.list_accounts()

    @router.patch("/admin/users/{account_id}", status_code=status.HTTP_204_NO_CONTENT)
    async def set_user_status(
        account_id: str,
        payload: AccountStatusRequest,
        principal: Annotated[Principal, Depends(get_web_administrator)],
        service: Annotated[AuthService, Depends(get_auth_service)],
        csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
    ) -> None:
        service.require_csrf(principal, csrf_token)
        service.set_account_status(account_id, payload.status)

    @router.delete("/admin/users/{account_id}", status_code=status.HTTP_204_NO_CONTENT)
    async def delete_user(
        account_id: str,
        payload: AccountDeleteRequest,
        principal: Annotated[Principal, Depends(get_web_administrator)],
        service: Annotated[AuthService, Depends(get_auth_service)],
        csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
    ) -> None:
        service.require_csrf(principal, csrf_token)
        service.delete_account(account_id, payload.confirm_username)

    @router.patch("/admin/registration", status_code=status.HTTP_204_NO_CONTENT)
    async def set_registration_mode(
        payload: RegistrationModeRequest,
        principal: Annotated[Principal, Depends(get_web_administrator)],
        service: Annotated[AuthService, Depends(get_auth_service)],
        csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
    ) -> None:
        service.require_csrf(principal, csrf_token)
        service.set_registration_mode(payload.registration_mode)

    @router.get("/admin/api-keys")
    async def api_keys(
        principal: Annotated[Principal, Depends(get_web_administrator)],
        service: Annotated[AuthService, Depends(get_auth_service)],
    ) -> list[dict[str, object]]:
        return service.list_api_keys(principal.account_id)

    @router.post("/admin/api-keys", status_code=status.HTTP_201_CREATED)
    async def create_api_key(
        payload: ApiKeyRequest,
        principal: Annotated[Principal, Depends(get_web_administrator)],
        service: Annotated[AuthService, Depends(get_auth_service)],
        csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
    ) -> dict[str, object]:
        service.require_csrf(principal, csrf_token)
        key, raw_key = service.create_api_key(principal.account_id, payload)
        return {**key, "token": raw_key}

    @router.delete("/admin/api-keys/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
    async def revoke_api_key(
        key_id: str,
        principal: Annotated[Principal, Depends(get_web_administrator)],
        service: Annotated[AuthService, Depends(get_auth_service)],
        csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
    ) -> None:
        service.require_csrf(principal, csrf_token)
        service.revoke_api_key(principal.account_id, key_id)

    @router.post("/recovery", status_code=status.HTTP_204_NO_CONTENT)
    async def recover(
        payload: RecoveryRequest,
        request: Request,
        service: Annotated[AuthService, Depends(get_auth_service)],
    ) -> None:
        if not is_loopback_client(request):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Recovery requires a loopback client")
        service.recover_administrator(payload)

    return router


def create_recovery_token(database: Database, secret_dir: Path) -> str:
    row = database.connection.execute(
        "SELECT 1 FROM accounts WHERE role = 'administrator' LIMIT 1"
    ).fetchone()
    if row is None:
        raise RuntimeError("Administrator is not configured")
    path = secret_dir / "recovery.token"
    path.unlink(missing_ok=True)
    token = secrets.token_urlsafe(32)
    _write_secret(path, token)
    return token
