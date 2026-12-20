from __future__ import annotations

import os
from pathlib import Path

from pydantic import Field

from ..storage.filesystem import ensure_private_directory, ensure_private_file
from ..tasks.schema import StrictModel

SECRETS_INCLUDE = "pjsip_secrets.conf"


class GenericSipProfile(StrictModel):
    name: str = Field(min_length=1, max_length=64)
    host: str = Field(min_length=1, max_length=255)
    port: int = Field(default=5060, ge=1, le=65535)
    username: str = Field(min_length=1, max_length=128)
    caller_id: str = Field(min_length=1, max_length=64)
    transport: str = Field(default="udp", pattern="^(udp|tls)$")
    codecs: list[str] = Field(default_factory=lambda: ["alaw", "ulaw"])


def _transport_name(profile: GenericSipProfile) -> str:
    return f"transport-{profile.transport}"


def render_pjsip(profile: GenericSipProfile) -> str:
    """Render the non-secret PJSIP config; credentials live in the include file."""
    codecs = "\n".join(f"allow={codec}" for codec in profile.codecs)
    return "\n".join(
        [
            f'#include "{SECRETS_INCLUDE}"',
            "",
            "[global]",
            "type=global",
            "endpoint_identifier_order=username,ip",
            "",
            "[transport-udp]",
            "type=transport",
            "protocol=udp",
            "bind=0.0.0.0:5060",
            "",
            "[transport-tls]",
            "type=transport",
            "protocol=tls",
            "bind=0.0.0.0:5061",
            "",
            f"[{profile.name}]",
            "type=endpoint",
            f"transport={_transport_name(profile)}",
            f"context={profile.name}",
            "disallow=all",
            codecs,
            f"outbound_auth={profile.name}-auth",
            f"aors={profile.name}",
            f"from_user={profile.caller_id}",
            f"from_domain={profile.host}",
            f"callerid={profile.caller_id}",
            # EEA destinations require a valid P-Asserted-Identity with a real
            # dialable CLI; the SIP auth username is not a dialable number.
            "send_pai=yes",
            "send_rpid=yes",
            "",
            f"[{profile.name}]",
            "type=aor",
            f"contact=sip:{profile.host}:{profile.port}",
            "",
            f"[{profile.name}-registration]",
            "type=registration",
            f"transport={_transport_name(profile)}",
            f"outbound_auth={profile.name}-auth",
            f"server_uri=sip:{profile.host}:{profile.port}",
            f"client_uri=sip:{profile.username}@{profile.host}:{profile.port}",
            f"contact_user={profile.username}",
            "retry_interval=60",
            "",
        ]
    )


def render_pjsip_secrets(profile: GenericSipProfile, password: str) -> str:
    return "\n".join(
        [
            f"[{profile.name}-auth]",
            "type=auth",
            "auth_type=userpass",
            f"username={profile.username}",
            f"password={password}",
            "",
        ]
    )


def write_pjsip_configs(
    directory: Path, profile: GenericSipProfile, password: str
) -> dict[str, Path]:
    """Write isolated config + owner-only secret include. Never logs the password."""
    ensure_private_directory(directory)
    main = directory / "pjsip.conf"
    secrets = directory / SECRETS_INCLUDE
    main.write_text(render_pjsip(profile), encoding="utf-8")
    os.chmod(main, 0o600)
    descriptor = os.open(secrets, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(descriptor, render_pjsip_secrets(profile, password).encode())
    finally:
        os.close(descriptor)
    ensure_private_file(secrets)
    return {"pjsip": main, "secrets": secrets}
