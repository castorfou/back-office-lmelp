"""Organisation du plugin Calibre : règles sans Calibre ni Qt, pas d'assert (Issue #559)."""

import ast
import sys
from pathlib import Path


RACINE = Path(__file__).parent.parent
PLUGIN = RACINE / "tools" / "calibre-plugin" / "plugin"


def modules(dossier: Path) -> list[Path]:
    fichiers = sorted(dossier.rglob("*.py"))
    assert fichiers, f"aucun module dans {dossier}"
    return fichiers


def test_les_regles_n_importent_que_la_bibliotheque_standard() -> None:
    interdits = []
    for fichier in modules(PLUGIN / "regles"):
        for noeud in ast.walk(ast.parse(fichier.read_text())):
            if isinstance(noeud, ast.Import):
                noms = [alias.name for alias in noeud.names]
            elif isinstance(noeud, ast.ImportFrom) and noeud.level == 0:
                noms = [noeud.module or ""]
            elif isinstance(noeud, ast.ImportFrom) and noeud.level > 1:
                noms = ["..hors de regles"]
            else:
                continue
            interdits += [
                f"{fichier.name}: {nom}"
                for nom in noms
                if nom.split(".")[0] not in sys.stdlib_module_names
            ]
    assert interdits == []


def test_aucun_assert_dans_le_plugin() -> None:
    """Le Python de Calibre les ignore : un garde-fou doit lever une exception."""
    asserts = [
        f"{fichier.relative_to(PLUGIN)}:{noeud.lineno}"
        for fichier in modules(PLUGIN)
        for noeud in ast.walk(ast.parse(fichier.read_text()))
        if isinstance(noeud, ast.Assert)
    ]
    assert asserts == []


def test_l_image_docker_du_backend_embarque_le_plugin() -> None:
    dockerfile = (RACINE / "docker/build/backend/Dockerfile").read_text()

    assert (
        "COPY tools/calibre-plugin/plugin/ /app/tools/calibre-plugin/plugin/"
        in dockerfile
    )
    ignores = (RACINE / ".dockerignore").read_text().splitlines()
    assert "tools/" not in ignores
