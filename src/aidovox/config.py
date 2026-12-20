from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


class ConfigurationError(ValueError):
    """Raised when runtime configuration is unsafe or inconsistent."""


def _path_from_env(name: str, default: Path) -> Path:
    value = os.environ.get(name)
    return Path(value).expanduser().resolve() if value else default.resolve()


def _optional_path_from_env(name: str) -> Path | None:
    value = os.environ.get(name)
    return Path(value).expanduser().resolve() if value else None


def _port_from_env(name: str, default: int) -> int:
    raw = os.environ.get(name, str(default))
    try:
        port = int(raw)
    except ValueError as error:
        raise ConfigurationError(f"{name} must be an integer") from error
    if not 1 <= port <= 65535:
        raise ConfigurationError(f"{name} must be between 1 and 65535")
    return port


def _bool_from_env(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    normalized = raw.strip().casefold()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise ConfigurationError(f"{name} must be a boolean")


@dataclass(frozen=True, slots=True)
class Settings:
    data_dir: Path
    secret_dir: Path
    artifact_dir: Path
    web_bind: str = "127.0.0.1"
    web_port: int = 8000
    deployment_profile: str = "cpu-compose"
    tls_cert_file: Path | None = None
    tls_key_file: Path | None = None
    trust_loopback_publish: bool = False
    runtime_enabled: bool = False
    runtime_host: str = "0.0.0.0"
    runtime_port: int = 9092

    @classmethod
    def from_env(cls, *, base_dir: Path | None = None) -> Settings:
        base = (base_dir or Path.cwd()).resolve()
        data_dir = _path_from_env("AIDOVOX_DATA_DIR", base / ".local" / "instance")
        settings = cls(
            data_dir=data_dir,
            secret_dir=_path_from_env("AIDOVOX_SECRET_DIR", data_dir / "secrets"),
            artifact_dir=_path_from_env("AIDOVOX_ARTIFACT_DIR", data_dir / "artifacts"),
            web_bind=os.environ.get("AIDOVOX_WEB_BIND", "127.0.0.1"),
            web_port=_port_from_env("AIDOVOX_WEB_PORT", 8000),
            deployment_profile=os.environ.get("AIDOVOX_DEPLOYMENT_PROFILE", "cpu-compose"),
            tls_cert_file=_optional_path_from_env("AIDOVOX_TLS_CERT_FILE"),
            tls_key_file=_optional_path_from_env("AIDOVOX_TLS_KEY_FILE"),
            trust_loopback_publish=_bool_from_env("AIDOVOX_TRUST_LOOPBACK_PUBLISH"),
            runtime_enabled=_bool_from_env("AIDOVOX_RUNTIME_ENABLED"),
            runtime_host=os.environ.get("AIDOVOX_RUNTIME_HOST", "0.0.0.0"),
            runtime_port=_port_from_env("AIDOVOX_RUNTIME_PORT", 9092),
        )
        settings.validate()
        return settings

    @property
    def database_path(self) -> Path:
        return self.data_dir / "aidovox.sqlite3"

    def validate(self) -> None:
        if not self.web_bind.strip():
            raise ConfigurationError("AIDOVOX_WEB_BIND cannot be empty")
        if (self.tls_cert_file is None) != (self.tls_key_file is None):
            raise ConfigurationError("TLS certificate and key must be configured together")
        for name, path in (
            ("secret_dir", self.secret_dir),
            ("artifact_dir", self.artifact_dir),
        ):
            if not path.is_relative_to(self.data_dir):
                raise ConfigurationError(f"{name} must be inside data_dir")
        for name, path in (
            ("tls_cert_file", self.tls_cert_file),
            ("tls_key_file", self.tls_key_file),
        ):
            if path is not None and not path.is_relative_to(self.secret_dir):
                raise ConfigurationError(f"{name} must be inside secret_dir")
