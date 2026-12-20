# WSL2 CPU (Compose)

Run these commands from WSL2 with Docker Compose available. A clean WSL2 installation has yet to be validated.

```sh
# From the project root inside WSL2:
docker compose up -d
```

- CPU only: use `compose.yaml`.
- CUDA inside WSL2 is **not supported by default**; it is marked supported only after a
  separate successful run on a machine with the NVIDIA WSL driver.
- Publish on host loopback (`127.0.0.1`) unless a TLS/reverse-proxy boundary is set up.
- By default instance data is stored in the Compose volume `aidovox-data`. See the [installation guide](../../docs/operations/install.md) for the optional host directory.
