#!/usr/bin/env bash
set -euo pipefail

repo="${1:?Repositorio nao informado}"
file="${2:?Pacote nao informado}"
tag="${3:?Tag nao informada}"

[[ "$repo" =~ ^[a-zA-Z0-9._-]+$ ]] || exit 1
test -f "$file"

version="$(dpkg-deb -f "$file" Version)"

expected_tag="v$version"
# Git ref names cannot contain the Debian pre-release separator (~).
# Accept the canonical mapping only for the Shell and its companion theme.
if [[ "$repo" == "perspicio-shell" && "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+~teste[0-9]+(\+ui[0-9]+)?$ ]]; then
    package="$(dpkg-deb -f "$file" Package)"
    case "$package" in
        perspicio-shell|perspicio-sddm-theme) expected_tag="v${version//\~/-}" ;;
        *) exit 1 ;;
    esac
fi

if [[ "$tag" != "$expected_tag" ]]; then
    echo "ERRO: tag incompativel com a versao" >&2
    exit 1
fi

commit="$(gh api \
    "repos/PerspicioOS/$repo/commits/$tag" \
    --jq '.sha')"

[[ "$commit" =~ ^[0-9a-f]{40}$ ]] || exit 1

gh attestation verify "$file" \
    --repo "PerspicioOS/$repo" \
    --signer-workflow "PerspicioOS/$repo/.github/workflows/build.yml" \
    --source-ref "refs/tags/$tag" \
    --source-digest "$commit" \
    --deny-self-hosted-runners

echo "Proveniencia aprovada: $repo $version"
