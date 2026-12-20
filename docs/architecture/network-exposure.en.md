# Network access

[Русская версия](network-exposure.md)

AidoVox serves the web UI and API over HTTP on `127.0.0.1:8000` by default
when run directly. Set `AIDOVOX_WEB_BIND` and `AIDOVOX_WEB_PORT`
to configure the listen address and port.

The default Compose profile listens on `0.0.0.0` inside the container and
publishes the port on host loopback only. It sets
`AIDOVOX_TRUST_LOOPBACK_PUBLISH=true` to allow first-run setup through
that port. Keep the port mapping on host loopback when using this setting.

For first-run setup on a remote host, use an SSH tunnel to its loopback port.
Under WSL2, access from Windows depends on WSL and host network settings.

## HTTPS

For a direct launch, set `AIDOVOX_TLS_CERT_FILE` and
`AIDOVOX_TLS_KEY_FILE` to the certificate and key paths. The
`scripts/gen_self_signed_tls.sh` script generates a self-signed certificate and
prints its SHA-256 fingerprint in the terminal. Configure trust on the client.
[Installation guide](../operations/install.md)

The local MCP server uses stdio and connects to the HTTP API over loopback.
