#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

TEMP=$(mktemp -d)
trap 'rm -rf "$TEMP"' EXIT

bash scripts/verify-pool.sh

gpgv \
    --keyring "$PWD/perspicio-archive-keyring.gpg" \
    --output "$TEMP/Release" \
    dists/trixie/InRelease

gpgv \
    --keyring "$PWD/perspicio-archive-keyring.gpg" \
    dists/trixie/Release.gpg \
    dists/trixie/Release

cmp "$TEMP/Release" dists/trixie/Release

echo "Metadados assinados identicos."

python3 scripts/verify-metadata.py

echo "CADEIA DE INTEGRIDADE APROVADA"
