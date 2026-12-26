"""Gera DebOverride a partir dos lançadores do pool, sem executar os pacotes."""
import configparser
import re
import subprocess
import tarfile
from pathlib import Path


def launcher(package, path):
    target = f"usr/share/applications/{package}.desktop"
    with subprocess.Popen(["dpkg-deb", "--fsys-tarfile", path], stdout=subprocess.PIPE) as proc:
        data = None
        with tarfile.open(fileobj=proc.stdout, mode="r|") as archive:
            for item in archive:
                if item.name.removeprefix("./") == target and item.isfile() and item.size <= 65536:
                    data = archive.extractfile(item).read()
        while proc.stdout.read(65536):
            pass
        if proc.wait():
            raise ValueError(path)
    if not data:
        return None
    desktop = configparser.ConfigParser(interpolation=None)
    desktop.read_string(data.decode())
    entry = desktop["Desktop Entry"]
    if (entry.get("Type") != "Application" or entry.getboolean("Hidden", False)
            or entry.getboolean("NoDisplay", False) or not entry.get("Exec")):
        return None
    name = entry.get("Name", "")
    if not re.fullmatch(r"[^<>\x00-\x1f]{1,80}", name):
        raise ValueError(f"Nome inválido em {path}")
    return name


def main():
    repos = set(Path("conf/repositories.list").read_text().splitlines())
    files = subprocess.check_output(
        ["reprepro", "-b", ".", "--list-format", r"${package} ${$filekey}\n", "list", "trixie"],
        text=True)
    for line in files.splitlines():
        package, path = line.split()
        if package in repos:
            name = launcher(package, path)
            if name:
                print(package, "X-PStore-Name", name)


if __name__ == "__main__":
    main()
