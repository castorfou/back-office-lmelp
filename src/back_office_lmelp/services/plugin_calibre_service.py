"""ZIP du plugin Calibre, assemblé à la demande (Issue #559)."""

import ast
import io
import json
import re
import zipfile
from pathlib import Path


# Même disposition dans le dépôt et dans l'image Docker (/app/src, /app/tools)
DOSSIER = Path(__file__).resolve().parents[3] / "tools" / "calibre-plugin" / "plugin"
EXTENSIONS = {".py", ".txt", ".png"}

# Même règle que regles/adresse.py du plugin : tests/fixtures/adresses_lmelp.py
ADRESSE = re.compile(
    r"(?P<origine>https?://(?:[a-z0-9._-]+|\[[0-9a-f:.]+\])(?::(?P<port>[0-9]{1,5}))?)/?",
    re.IGNORECASE,
)


class AdresseInvalideError(ValueError):
    pass


def normaliser_adresse(texte: str) -> str:
    trouve = ADRESSE.fullmatch(texte.strip())
    if trouve is None or int(trouve["port"] or 1) not in range(1, 65536):
        raise AdresseInvalideError(
            "Adresse de lmelp refusée : http(s)://serveur[:port] attendu"
        )
    return trouve["origine"].lower()


def version() -> str:
    """Version écrite dans le plugin, lue sans l'exécuter (il importe Calibre)."""
    for noeud in ast.walk(ast.parse((DOSSIER / "__init__.py").read_text("utf-8"))):
        if (
            isinstance(noeud, ast.Assign)
            and isinstance(noeud.targets[0], ast.Name)
            and noeud.targets[0].id == "version"
        ):
            return ".".join(str(n) for n in ast.literal_eval(noeud.value))
    raise ValueError("Version introuvable dans le plugin Calibre")


def construire_zip(adresse: str) -> bytes:
    """ZIP à charger dans Calibre, avec l'adresse de lmelp inscrite dedans."""
    inscrite = normaliser_adresse(adresse)
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w", zipfile.ZIP_DEFLATED) as archive:
        for fichier in sorted(DOSSIER.rglob("*")):
            if fichier.is_file() and fichier.suffix in EXTENSIONS:
                nom = fichier.relative_to(DOSSIER).as_posix()
                archive.writestr(nom, fichier.read_bytes())
        archive.writestr("lmelp.json", json.dumps({"adresse": inscrite}))
    return tampon.getvalue()
