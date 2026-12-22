#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

: "${GH_TOKEN:?GH_TOKEN não definido}"

export LC_ALL=C

while IFS= read -r repo || [[ -n "$repo" ]]; do
    [[ -z "$repo" || "$repo" == \#* ]] && continue

    gh api --paginate \
        "repos/PerspicioOS/$repo/releases" \
        --jq '.[] | select(.draft == false) | .assets[] |
        select(.name | endswith(".deb")) |
        [.id, .name, .size, .updated_at, (.digest // "")] |
        @tsv' |
        awk -v repo="$repo" 'BEGIN {OFS="\t"} {print repo, $0}'

done < conf/repositories.list | sort
