#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

: "${GH_TOKEN:?GH_TOKEN não definido}"

WORKDIR="$(mktemp -d)"
trap 'rm -rf "$WORKDIR"' EXIT

while IFS= read -r repo; do
    [[ -z "$repo" || "$repo" == \#* ]] && continue

    echo "Verificando PerspicioOS/$repo"

    gh api --paginate \
        "repos/PerspicioOS/$repo/releases" \
        --jq '.[] | select(.draft == false) | .assets[] |
        select(.name | endswith(".deb")) |
        [.id, .name] | @tsv' > "$WORKDIR/assets"

    while IFS=$'\t' read -r id name; do
        [[ -z "$id" ]] && continue
        [[ "$name" =~ ^[a-zA-Z0-9.+_~-]+\.deb$ ]] || exit 1

        file="$WORKDIR/$name"

        gh api \
            -H "Accept: application/octet-stream" \
            "repos/PerspicioOS/$repo/releases/assets/$id" \
            > "$file"

        package="$(dpkg-deb -f "$file" Package)"
        version="$(dpkg-deb -f "$file" Version)"
        arch="$(dpkg-deb -f "$file" Architecture)"

        case "$arch" in
            amd64|all) ;;
            *) continue ;;
        esac

        case "$repo:$package" in
            pimage:iris|ptext:textus|pmedia:audire)
                echo "Ignorando pacote legado: $package"
                continue
                ;;
            perspicio-ui:qml6-module-perspicio-ui) ;;
            perspicio-ui:perspicio-ui-gallery) ;;
            perspicio-core:perspicio-core|perspicio-core:perspicio-defaults|perspicio-core:perspicio-desktop|perspicio-core:perspicio-release) ;;
            *)
                if [[ "$repo" != "$package" ]]; then
                    echo "Pacote inesperado: $package"
                    exit 1
                fi
                ;;
        esac

        current="$(reprepro -b . list trixie "$package" |
            awk '{print $NF}' | head -n 1)"

        if [[ -z "$current" ]] ||
            dpkg --compare-versions "$version" gt "$current"; then

            echo "Importando $package $version"

            reprepro -b . --export=never \
                includedeb trixie "$file"
        else
            echo "$package $version: sem atualização"
        fi

    done < "$WORKDIR/assets"

done < conf/repositories.list

echo "Sincronização concluída."
