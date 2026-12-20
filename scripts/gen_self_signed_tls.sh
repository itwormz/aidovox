#!/usr/bin/env bash
# Generate a self-signed TLS certificate for the local web UI and print its fingerprint.
# No domain/DNS/ACME management: this is a local convenience, not a public CA flow.
set -euo pipefail

DIR="${1:-./.local/tls}"
HOST="${2:-localhost}"

mkdir -p "$DIR"
chmod 700 "$DIR"

openssl req -x509 -newkey rsa:2048 -nodes \
  -keyout "$DIR/key.pem" -out "$DIR/cert.pem" -days 825 \
  -subj "/CN=$HOST" \
  -addext "subjectAltName=DNS:$HOST,IP:127.0.0.1" >/dev/null 2>&1

chmod 600 "$DIR/key.pem" "$DIR/cert.pem"

echo "TLS files written to $DIR (owner-only)."
openssl x509 -in "$DIR/cert.pem" -noout -fingerprint -sha256
echo "Set:"
echo "  AIDOVOX_TLS_CERT_FILE=$DIR/cert.pem"
echo "  AIDOVOX_TLS_KEY_FILE=$DIR/key.pem"
