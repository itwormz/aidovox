"""Local install preflight. No secrets, no network calls, no remote state changes."""

from __future__ import annotations

import argparse
import shutil
import socket
import sys
from pathlib import Path

from aidovox.config import Settings

LOOPBACK = {"127.0.0.1", "::1", "localhost"}


def port_free(host: str, port: int) -> bool:
    bind_host = "127.0.0.1" if host in LOOPBACK else host
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((bind_host, port))
            return True
        except OSError:
            return False


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--min-free-gb", type=float, default=1.0)
    args = parser.parse_args()
    settings = Settings.from_env()
    base = settings.data_dir if settings.data_dir.exists() else Path.cwd()
    free_gb = shutil.disk_usage(base).free / 1e9
    tls = bool(settings.tls_cert_file and settings.tls_key_file)
    results = [
        ("python>=3.13", sys.version_info >= (3, 13), sys.version.split()[0]),
        (f"disk_free>={args.min_free_gb}GB", free_gb >= args.min_free_gb, f"{free_gb:.1f}"),
        ("deployment_profile", True, settings.deployment_profile),
        ("web_bind_loopback", settings.web_bind in LOOPBACK, settings.web_bind),
        ("web_port_free", port_free(settings.web_bind, settings.web_port), str(settings.web_port)),
        ("tls", True, "configured" if tls else "http (loopback)"),
    ]
    ok = all(passed for _, passed, _ in results)
    for name, passed, detail in results:
        print(f"{'ok  ' if passed else 'FAIL'} {name}: {detail}")
    print("preflight:", "passed" if ok else "failed")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
