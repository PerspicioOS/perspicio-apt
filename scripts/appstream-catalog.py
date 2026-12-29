#!/usr/bin/env python3
"""Gera o catálogo AppStream (DEP-11) dos aplicativos nativos a partir dos pacotes do pool.

Uso, na raiz do repositório e depois de "reprepro export" (antes de assinar):

    python3 scripts/appstream-catalog.py

Entram os pacotes com X-PStore-Name no índice Packages. Nada é instalado nem executado: o
lançador, o metainfo e os ícones são lidos de dentro do .deb. As capturas de tela vêm de
media/screenshots/<pacote>/*.png, em ordem alfabética. Os arquivos gerados entram nas somas do
Release, que a etapa seguinte assina.
"""
import configparser
import gzip
import hashlib
import html
import io
import json
import re
import struct
import subprocess
import tarfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path

DIST = Path("dists/trixie")
DEP11 = "main/dep11"
# A PStore reconhece a origem oficial por "perspicio_os", como no PackageKit
ORIGIN = "perspicio_os-trixie-main"
MEDIA_URL = "https://perspicioos.github.io/perspicio-apt/media"
MEDIA = Path("media/screenshots")
SIZES = (48, 64, 128)
LIMIT = 4 * 1024 * 1024
MAX_SCREENSHOTS = 8
XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"


def png_size(data, name):
    if len(data) < 24 or data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
        raise ValueError(f"PNG inválido: {name}")
    return struct.unpack(">II", data[16:24])


def packages():
    """Pacotes nativos do índice: (pacote, nome na loja, descrição curta, arquivo)."""
    for paragraph in (DIST / "main/binary-amd64/Packages").read_text().strip().split("\n\n"):
        fields = dict(line.split(":", 1) for line in paragraph.splitlines() if line[0] not in " \t")
        fields = {key: value.strip() for key, value in fields.items()}
        if "X-PStore-Name" in fields:
            yield fields["Package"], fields["X-PStore-Name"], fields["Description"], fields["Filename"]


def read_deb(package, path):
    """Lançador, metainfo e ícones do pacote, sem extrair nada para o disco."""
    icon = re.compile(rf"usr/share/icons/hicolor/(\d+x\d+|scalable)/apps/{re.escape(package)}\.(png|svg)")
    wanted = {
        f"usr/share/applications/{package}.desktop": "desktop",
        f"usr/share/metainfo/org.perspicioos.{package}.metainfo.xml": "metainfo",
    }
    found = {}
    with subprocess.Popen(["dpkg-deb", "--fsys-tarfile", path], stdout=subprocess.PIPE) as proc:
        with tarfile.open(fileobj=proc.stdout, mode="r|") as archive:
            for item in archive:
                name = item.name.removeprefix("./")
                match = icon.fullmatch(name)
                key = wanted.get(name) or (match and match[1])
                if key and item.isfile() and item.size <= LIMIT:
                    found[key] = archive.extractfile(item).read()
        while proc.stdout.read(65536):
            pass
        if proc.wait():
            raise ValueError(path)
    if "desktop" not in found:
        raise ValueError(f"Lançador ausente em {path}")
    return found


def icon_png(files, size, package):
    data = files.get(f"{size}x{size}")
    if data is None:
        if "scalable" not in files:
            raise ValueError(f"{package}: sem ícone {size}x{size} nem SVG")
        data = subprocess.run(["rsvg-convert", "-w", str(size), "-h", str(size)],
                              input=files["scalable"], stdout=subprocess.PIPE, check=True).stdout
    if png_size(data, package) != (size, size):
        raise ValueError(f"{package}: ícone {size}x{size} com outro tamanho")
    return data


def desktop_text(entry, key):
    texts = {"C": entry[key]} if entry.get(key) else {}
    for name, value in entry.items():
        if match := re.fullmatch(rf"{key}\[(\w+)\]", name):
            texts[match[1].replace("_", "-")] = value
    return texts


def localized(root, tag):
    return {node.get(XML_LANG, "C"): " ".join("".join(node.itertext()).split()) for node in root.findall(tag)}


def descriptions(root):
    """Um texto por idioma. Uma tradução leva só o que foi traduzido, sem misturar idiomas."""
    result = {}
    node = root.find("description")
    if node is None:
        return result

    def text(element):
        return html.escape(" ".join("".join(element.itertext()).split()), quote=False)

    langs = {element.get(XML_LANG, "C") for element in node.iter()}
    for lang in sorted(langs | {"C"}):
        out = ""
        for block in node:
            if block.tag == "p" and block.get(XML_LANG, "C") == lang:
                out += f"<p>{text(block)}</p>"
            elif block.tag in ("ul", "ol"):
                items = "".join(f"<li>{text(i)}</li>" for i in block
                                if i.get(XML_LANG, block.get(XML_LANG, "C")) == lang)
                out += f"<{block.tag}>{items}</{block.tag}>" if items else ""
        if out:
            result[lang] = out
    return result


def screenshots(package):
    folder = MEDIA / package
    files = sorted(folder.glob("*.png")) if folder.is_dir() else []
    if len(files) > MAX_SCREENSHOTS:
        raise ValueError(f"{package}: mais de {MAX_SCREENSHOTS} capturas")
    result = []
    for file in files:
        if file.is_symlink() or not re.fullmatch(r"[a-z0-9][a-z0-9-]*\.png", file.name):
            raise ValueError(f"Nome de captura inválido: {file}")
        width, height = png_size(file.read_bytes(), file)
        image = {"url": f"screenshots/{package}/{file.name}", "width": width, "height": height}
        shot = {"source-image": image, "thumbnails": []}
        if not result:
            shot["default"] = True
        result.append(shot)
    return result


def component(package, store_name, summary, files):
    desktop = configparser.ConfigParser(interpolation=None)
    desktop.optionxform = str
    desktop.read_string(files["desktop"].decode())
    entry = desktop["Desktop Entry"]
    data = {
        "Type": "desktop-application",
        "ID": f"org.perspicioos.{package}",
        "Package": package,
        "Name": {**desktop_text(entry, "Name"), "C": store_name},
        "Summary": {"C": summary, **desktop_text(entry, "Comment")},
        "Developer": {"id": "org.perspicioos", "name": {"C": "Perspicio OS"}},
        "Url": {"homepage": f"https://github.com/PerspicioOS/{package}"},
        "Launchable": {"desktop-id": [f"{package}.desktop"]},
        "Icon": {
            "stock": package,
            "cached": [{"name": f"{package}_{package}.png", "width": s, "height": s} for s in SIZES],
        },
    }
    if categories := [c for c in entry.get("Categories", "").split(";") if c]:
        data["Categories"] = categories
    if keywords := [k for k in entry.get("Keywords", "").split(";") if k]:
        data["Keywords"] = {"C": keywords}
    if "metainfo" in files:
        root = ET.fromstring(files["metainfo"])
        if root.findtext("id") != data["ID"]:
            raise ValueError(f"{package}: identificador inesperado no metainfo")
        if names := localized(root, "name"):
            data["Name"] = names
        if summaries := localized(root, "summary"):
            data["Summary"] = summaries
        if text := descriptions(root):
            data["Description"] = text
        if license_id := root.findtext("project_license"):
            data["ProjectLicense"] = license_id
    if shots := screenshots(package):
        data["Screenshots"] = shots
    return data


def packed(data):
    return gzip.compress(data, 9, mtime=0)


def icon_tar(icons):
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w", format=tarfile.USTAR_FORMAT) as archive:
        for name, data in sorted(icons.items()):
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mode = 0o644
            archive.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


def update_release(names):
    """Acrescenta os arquivos às listas de somas do Release gerado pelo reprepro."""
    algorithms = {"MD5Sum:": "md5", "SHA1:": "sha1", "SHA256:": "sha256"}
    path = DIST / "Release"
    lines = [line for line in path.read_text().splitlines() if f" {DEP11}/" not in line]
    if not set(algorithms) <= set(lines):
        raise ValueError("Release sem as listas de somas esperadas")
    out = []
    for line in lines:
        out.append(line)
        if line in algorithms:
            for name in names:
                data = (DIST / name).read_bytes()
                out.append(f" {hashlib.new(algorithms[line], data).hexdigest()} {len(data)} {name}")
    path.write_text("\n".join(out) + "\n")


def main():
    # JSON é YAML válido: dispensa uma biblioteca de YAML
    documents = [{
        "File": "DEP-11", "Version": "1.0", "Origin": ORIGIN, "MediaBaseUrl": MEDIA_URL,
        "Time": time.strftime("%Y%m%dT%H%M%S", time.gmtime()),
    }]
    icons = {size: {} for size in SIZES}
    known = set()
    for package, name, summary, path in packages():
        files = read_deb(package, path)
        documents.append(component(package, name, summary, files))
        for size in SIZES:
            icons[size][f"{package}_{package}.png"] = icon_png(files, size, package)
        known.add(package)
    if not known:
        raise ValueError("Nenhum aplicativo nativo no índice")
    if MEDIA.is_dir():
        if orphans := {p.name for p in MEDIA.iterdir()} - known:
            raise ValueError(f"Capturas sem pacote: {', '.join(sorted(orphans))}")

    # O appstreamcli procura uma linha começada por "Origin:" e, sem ela, não extrai os ícones.
    # Por isso o cabeçalho é YAML comum, uma chave por linha.
    header = "".join(f"{key}: {json.dumps(value)}\n" for key, value in documents[0].items())
    outputs = {"Components-amd64.yml": ("---\n" + header + "".join(
        "---\n" + json.dumps(d, ensure_ascii=False, indent=1) + "\n" for d in documents[1:])).encode()}
    if f"\nOrigin: {json.dumps(ORIGIN)}\n".encode() not in outputs["Components-amd64.yml"]:
        raise ValueError("Cabeçalho do catálogo sem a linha Origin")
    for size in SIZES:
        outputs[f"icons-{size}x{size}.tar"] = icon_tar(icons[size])
    folder = DIST / DEP11
    folder.mkdir(parents=True, exist_ok=True)
    names = []
    for name, data in outputs.items():
        for final, content in ((name, data), (name + ".gz", packed(data))):
            (folder / final).write_bytes(content)
            names.append(f"{DEP11}/{final}")
    update_release(sorted(names))
    shots = sum(len(d.get("Screenshots", [])) for d in documents)
    print(f"Catálogo AppStream: {len(known)} aplicativos, {shots} capturas de tela.")


if __name__ == "__main__":
    main()
