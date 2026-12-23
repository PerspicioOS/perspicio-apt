#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

test -d pool
test -d dists

if [[ -L pool || -L dists ]] ||
    [[ -n "$(find pool dists -type l -print -quit)" ]]; then
    echo "ERRO: link simbolico no repositorio." >&2
    exit 1
fi

test -s conf/pool.sha256

manifest="$(mktemp)"
trap 'rm -f "$manifest"' EXIT

find pool -type f -name '*.deb' -print0 \
    | LC_ALL=C sort -z \
    | xargs -0 -r sha256sum > "$manifest"

if ! diff -u conf/pool.sha256 "$manifest"; then
    echo "ERRO: inventario do pool divergente." >&2
    exit 1
fi

echo "Integridade do pool aprovada."
