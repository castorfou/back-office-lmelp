"""Plugin Calibre téléchargé depuis lmelp (Issue #559)."""

import ast
import io
import json
import zipfile

import pytest
from fastapi.testclient import TestClient

from back_office_lmelp.app import app
from tests.fixtures.adresses_lmelp import ACCEPTEES, REFUSEES


client = TestClient(app)
ADRESSE = "https://lmelp.exemple.fr"


def telecharger(adresse: str = ADRESSE) -> zipfile.ZipFile:
    reponse = client.get("/api/applis/plugin-calibre/zip", params={"adresse": adresse})
    assert reponse.status_code == 200, reponse.text
    return zipfile.ZipFile(io.BytesIO(reponse.content))


def test_le_zip_contient_le_plugin_et_l_adresse_recue() -> None:
    contenu = telecharger()

    assert contenu.testzip() is None
    noms = set(contenu.namelist())
    # ce que Calibre exige à la racine d'un plugin à plusieurs modules
    assert {"__init__.py", "plugin-import-name-lmelp.txt"} <= noms
    assert "images/lmelp.png" in noms
    assert json.loads(contenu.read("lmelp.json")) == {"adresse": ADRESSE}


def test_le_zip_ne_contient_que_les_fichiers_du_plugin() -> None:
    noms = telecharger().namelist()

    assert len(noms) == len(set(noms))
    assert {nom.rsplit(".", 1)[-1] for nom in noms} == {"py", "txt", "png", "json"}
    assert not [nom for nom in noms if "__pycache__" in nom]
    for nom in noms:
        if nom.endswith(".py"):
            ast.parse(telecharger().read(nom))


def test_la_version_annoncee_est_celle_du_zip() -> None:
    version = client.get("/api/applis/plugin-calibre").json()["version"]

    reponse = client.get("/api/applis/plugin-calibre/zip", params={"adresse": ADRESSE})
    assert reponse.headers["content-type"] == "application/zip"
    assert (
        reponse.headers["content-disposition"]
        == f'attachment; filename="lmelp-{version}.zip"'
    )
    source = telecharger().read("__init__.py").decode()
    assert f"version = ({version.replace('.', ', ')})" in source


@pytest.mark.parametrize(("recue", "inscrite"), ACCEPTEES)
def test_l_adresse_inscrite_est_normalisee(recue: str, inscrite: str) -> None:
    assert json.loads(telecharger(recue).read("lmelp.json"))["adresse"] == inscrite


@pytest.mark.parametrize("adresse", REFUSEES)
def test_une_adresse_invalide_est_refusee(adresse: str) -> None:
    reponse = client.get("/api/applis/plugin-calibre/zip", params={"adresse": adresse})

    assert reponse.status_code == 400
    assert "http" in reponse.json()["detail"]
