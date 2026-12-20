from pathlib import Path

import pytest

from aidovox.config import ConfigurationError, Settings


def test_defaults_are_local_and_loopback(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    for name in (
        "AIDOVOX_DATA_DIR",
        "AIDOVOX_SECRET_DIR",
        "AIDOVOX_ARTIFACT_DIR",
        "AIDOVOX_WEB_BIND",
        "AIDOVOX_WEB_PORT",
        "AIDOVOX_DEPLOYMENT_PROFILE",
        "AIDOVOX_TLS_CERT_FILE",
        "AIDOVOX_TLS_KEY_FILE",
        "AIDOVOX_TRUST_LOOPBACK_PUBLISH",
    ):
        monkeypatch.delenv(name, raising=False)

    settings = Settings.from_env(base_dir=tmp_path)

    assert settings.data_dir == tmp_path / ".local" / "instance"
    assert settings.secret_dir == settings.data_dir / "secrets"
    assert settings.artifact_dir == settings.data_dir / "artifacts"
    assert settings.web_bind == "127.0.0.1"
    assert settings.web_port == 8000
    assert settings.tls_cert_file is None
    assert settings.tls_key_file is None
    assert settings.trust_loopback_publish is False


def test_sensitive_directories_must_stay_inside_data_directory(tmp_path: Path) -> None:
    settings = Settings(
        data_dir=tmp_path / "data",
        secret_dir=tmp_path / "outside",
        artifact_dir=tmp_path / "data" / "artifacts",
    )

    with pytest.raises(ConfigurationError, match="secret_dir"):
        settings.validate()


def test_tls_certificate_and_key_must_be_paired_and_private(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    secret_dir = data_dir / "secrets"
    base = dict(
        data_dir=data_dir,
        secret_dir=secret_dir,
        artifact_dir=data_dir / "artifacts",
    )

    with pytest.raises(ConfigurationError, match="configured together"):
        Settings(**base, tls_cert_file=secret_dir / "server.crt").validate()

    with pytest.raises(ConfigurationError, match="tls_key_file"):
        Settings(
            **base,
            tls_cert_file=secret_dir / "server.crt",
            tls_key_file=tmp_path / "outside.key",
        ).validate()

    Settings(
        **base,
        tls_cert_file=secret_dir / "server.crt",
        tls_key_file=secret_dir / "server.key",
    ).validate()
