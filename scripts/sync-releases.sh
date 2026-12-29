#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

: "${GH_TOKEN:?GH_TOKEN não definido}"

# A politica de proveniencia e obrigatoria.
POLICY="conf/provenance-required.list"

if [[ ! -f "$POLICY" || ! -r "$POLICY" || ! -s "$POLICY" ]]; then
    echo "ERRO: politica de proveniencia ausente ou invalida" >&2
    exit 1
fi

for required in fine vox pimage ptext pmedia ppdf pshot pcalc pzip pulse pconfig pstore pemoji pvault scout perspicio-ui perspicio-core perspicio-branding perspicio-shell; do
    if ! grep -Fxq "$required" "$POLICY"; then
        echo "ERRO: proveniencia obrigatoria ausente para $required" >&2
        exit 1
    fi
done

WORKDIR="$(mktemp -d)"
trap 'rm -rf "$WORKDIR"' EXIT

while IFS= read -r repo; do
    [[ -z "$repo" || "$repo" == \#* ]] && continue

    echo "Verificando PerspicioOS/$repo"

    gh api --paginate \
        "repos/PerspicioOS/$repo/releases" \
        --jq '.[] | select(.draft == false) | .tag_name as $tag | .assets[] |
        select(.name | endswith(".deb")) |
        [.id, .name, $tag] | @tsv' > "$WORKDIR/assets"

    while IFS=$'\t' read -r id name tag; do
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
            perspicio-shell:perspicio-sddm-theme) ;;
            perspicio-ui:qml6-module-perspicio-ui) ;;
            perspicio-ui:perspicio-ui-gallery) ;;
            perspicio-core:perspicio-core|perspicio-core:perspicio-defaults|perspicio-core:perspicio-desktop|perspicio-core:perspicio-release|perspicio-core:perspicio-kwin-fix) ;;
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

            if grep -Fxq "$repo" "$POLICY"; then
                bash scripts/verify-provenance.sh "$repo" "$file" "$tag"
            fi

            echo "Importando $package $version"

            reprepro -b . --export=never \
                includedeb trixie "$file"
        else
            echo "$package $version: sem atualização"
        fi

    done < "$WORKDIR/assets"

done < conf/repositories.list

echo "Sincronização concluída."
