#!/usr/bin/env python3

import gzip
import hashlib
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dists/trixie"
INDEX = "main/binary-amd64/Packages"
DEP11 = "main/dep11"
DEP11_FILES = {
    f"{DEP11}/{name}{suffix}"
    for name in ("Components-amd64.yml", "icons-48x48.tar", "icons-64x64.tar", "icons-128x128.tar")
    for suffix in ("", ".gz")
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def safe_file(base, name):
    parts = name.split("/")

    require(
        all(p not in ("", ".", "..") for p in parts),
        f"Caminho invalido: {name}"
    )

    path = base

    for part in parts:
        path = path / part
        require(
            not path.is_symlink(),
            f"Link simbolico: {path}"
        )

    require(path.is_file(), f"Arquivo ausente: {path}")
    return path


def verify_file(path, size, sha):
    require(
        re.fullmatch(r"[0-9a-f]{64}", sha),
        f"SHA256 invalido: {path}"
    )

    require(
        path.stat().st_size == int(size),
        f"Tamanho divergente: {path}"
    )

    require(
        digest(path) == sha,
        f"SHA256 divergente: {path}"
    )


def main():
    for directory in ("pool", "dists"):
        base = ROOT / directory

        require(base.is_dir(), f"Diretorio ausente: {base}")
        require(not base.is_symlink(), f"Link: {base}")

        for path in base.rglob("*"):
            require(
                not path.is_symlink(),
                f"Link simbolico: {path}"
            )

    release = safe_file(DIST, "Release")
    section = False
    verified = set()

    for line in release.read_text().splitlines():
        if line == "SHA256:":
            section = True
            continue

        if not section:
            continue

        if not line.startswith(" "):
            break

        sha, size, name = line.split()

        require(name not in verified, f"Indice duplicado: {name}")

        verify_file(safe_file(DIST, name), size, sha)
        verified.add(name)

    expected = {
        INDEX,
        INDEX + ".gz",
        "main/binary-amd64/Release"
    }

    # Catálogo AppStream: ou está completo e assinado no Release, ou não existe
    if (DIST / DEP11).exists():
        expected |= DEP11_FILES

        present = {
            p.relative_to(DIST).as_posix()
            for p in (DIST / DEP11).rglob("*")
        }

        require(
            present == DEP11_FILES,
            "Arquivos inesperados no catalogo AppStream"
        )

        for name in DEP11_FILES:
            if name.endswith(".gz"):
                require(
                    gzip.decompress(safe_file(DIST, name).read_bytes())
                    == safe_file(DIST, name[:-3]).read_bytes(),
                    f"Conteudo divergente: {name}"
                )

    require(
        verified == expected,
        "Conjunto de indices SHA256 inesperado"
    )

    plain = safe_file(DIST, INDEX).read_bytes()

    compressed = gzip.decompress(
        safe_file(DIST, INDEX + ".gz").read_bytes()
    )

    require(plain == compressed, "Indices Packages divergentes")

    indexed = set()

    for paragraph in plain.decode("utf-8").strip().split("\n\n"):
        fields = {}

        for line in paragraph.splitlines():
            if line.startswith((" ", "\t")):
                continue

            key, value = line.split(":", 1)

            require(key not in fields, f"Campo duplicado: {key}")
            fields[key] = value.strip()

        name = fields["Filename"]

        require(
            name.startswith("pool/") and name.endswith(".deb"),
            f"Pacote fora do pool: {name}"
        )

        require(name not in indexed, f"Pacote duplicado: {name}")

        verify_file(
            safe_file(ROOT, name),
            fields["Size"],
            fields["SHA256"]
        )

        indexed.add(name)

    actual = {
        p.relative_to(ROOT).as_posix()
        for p in (ROOT / "pool").rglob("*.deb")
        if p.is_file()
    }

    require(indexed, "Indice de pacotes vazio")

    require(
        indexed == actual,
        "Divergencia entre o indice e o pool"
    )

    print(f"Indices verificados: {len(verified)}")
    print(f"Pacotes verificados: {len(indexed)}")
    print("Integridade dos metadados aprovada.")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"ERRO: {error}", file=sys.stderr)
        sys.exit(1)
