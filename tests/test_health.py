from pathlib import Path

from fastapi.testclient import TestClient

from aidovox.app import create_app
from aidovox.config import Settings


def test_health_and_capabilities_expose_no_paths(tmp_path: Path) -> None:
    data_dir = tmp_path / "instance"
    settings = Settings(
        data_dir=data_dir,
        secret_dir=data_dir / "secrets",
        artifact_dir=data_dir / "artifacts",
    )

    with TestClient(create_app(settings)) as client:
        assert client.get("/health/live").json() == {"status": "ok"}
        assert client.get("/health/ready").json() == {
            "status": "ready",
            "checks": {"database": "ready"},
        }
        capabilities = client.get("/capabilities").json()

    assert capabilities["capabilities"]["core"] == "ready"
    assert str(tmp_path) not in str(capabilities)
