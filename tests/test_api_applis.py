"""Dernière version publiée de lmelp-mobile, pour sa page d'installation (Issue #557).

GitHub est remplacé par un vrai serveur HTTP local : un mock du client ne verrait ni le
statut de la réponse, ni le parcours des pages.
"""

from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest
import pytest_asyncio
from aiohttp import web
from aiohttp.test_utils import TestServer

from back_office_lmelp.app import app
from back_office_lmelp.services import applis_service as module
from back_office_lmelp.services.applis_service import applis_service


DEPOT = "https://github.com/castorfou/lmelp-mobile/releases/download"


def release(tag: str, fichier: str, **champs: Any) -> dict[str, Any]:
    """Release au format de l'API GitHub (champs utiles, relevés le 1er janvier 2027)."""
    return {
        "tag_name": tag,
        "draft": False,
        "prerelease": False,
        "published_at": "2026-12-03T06:56:48Z",
        "assets": [
            {"name": fichier, "browser_download_url": f"{DEPOT}/{tag}/{fichier}"}
        ],
        **champs,
    }


def version(numero: str, **champs: Any) -> dict[str, Any]:
    return release(f"v{numero}", f"lmelp-mobile-v{numero}.apk", **champs)


DATA = release("data-v12", "lmelp.db")
PREVIEW = release("app-preview", "lmelp-mobile-preview-1.4.0.5.apk", prerelease=True)


class FauxGitHub:
    def __init__(self) -> None:
        self.pages: list[list[dict[str, Any]]] = []
        self.statut = 200
        self.appels = 0

    async def repondre(self, request: web.Request) -> web.Response:
        self.appels += 1
        if self.statut != 200:
            return web.json_response({"message": "panne"}, status=self.statut)
        page = int(request.query.get("page", "1"))
        contenu = self.pages[page - 1] if page <= len(self.pages) else []
        return web.json_response(contenu)


@pytest_asyncio.fixture
async def github(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[FauxGitHub]:
    faux = FauxGitHub()
    serveur = web.Application()
    serveur.router.add_get("/releases", faux.repondre)
    async with TestServer(serveur) as local:
        monkeypatch.setattr(module, "URL_RELEASES", str(local.make_url("/releases")))
        applis_service.oublier()
        yield faux
        applis_service.oublier()


async def lire() -> httpx.Response:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://lmelp") as c:
        return await c.get("/api/applis/lmelp-mobile")


@pytest.mark.asyncio
async def test_donne_la_derniere_version_de_l_appli_pas_la_release_des_donnees(
    github: FauxGitHub,
) -> None:
    github.pages = [[DATA, PREVIEW, version("1.4.0"), version("1.3.0")]]

    reponse = await lire()

    assert reponse.status_code == 200
    assert reponse.json() == {
        "version": "1.4.0",
        "publiee_le": "2026-12-03T06:56:48Z",
        "apk_url": f"{DEPOT}/v1.4.0/lmelp-mobile-v1.4.0.apk",
    }


@pytest.mark.asyncio
async def test_compare_les_versions_comme_des_nombres(github: FauxGitHub) -> None:
    github.pages = [[version("1.9.0"), version("1.10.0"), version("1.2.0")]]

    assert (await lire()).json()["version"] == "1.10.0"


@pytest.mark.asyncio
async def test_ecarte_brouillon_preversion_et_release_sans_apk(
    github: FauxGitHub,
) -> None:
    github.pages = [
        [
            version("2.3.0", draft=True),
            version("2.2.0", prerelease=True),
            version("2.1.0", assets=[]),
            version("1.4.0"),
        ]
    ]

    assert (await lire()).json()["version"] == "1.4.0"


@pytest.mark.asyncio
async def test_cherche_au_dela_de_la_premiere_page(github: FauxGitHub) -> None:
    github.pages = [[DATA], [version("1.4.0")]]

    assert (await lire()).json()["version"] == "1.4.0"


@pytest.mark.asyncio
async def test_s_arrete_quand_aucune_version_n_existe(github: FauxGitHub) -> None:
    github.pages = [[DATA]] * 50

    assert (await lire()).status_code == 503
    assert github.appels == 3


@pytest.mark.asyncio
async def test_github_en_panne_repond_503(github: FauxGitHub) -> None:
    github.statut = 403  # limite d'appels atteinte

    reponse = await lire()

    assert reponse.status_code == 503
    assert "introuvable" in reponse.json()["detail"]


@pytest.mark.asyncio
async def test_github_injoignable_repond_503(
    github: FauxGitHub, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(module, "URL_RELEASES", "http://127.0.0.1:1/releases")

    assert (await lire()).status_code == 503


@pytest.mark.asyncio
async def test_ne_rappelle_pas_github_dans_l_heure(
    github: FauxGitHub, monkeypatch: pytest.MonkeyPatch
) -> None:
    maintenant = 1000.0
    monkeypatch.setattr(module, "horloge", lambda: maintenant)
    github.pages = [[version("1.4.0")]]
    await lire()
    github.pages = [[version("1.5.0")]]

    maintenant += 3599
    assert (await lire()).json()["version"] == "1.4.0"
    assert github.appels == 1

    maintenant += 2
    assert (await lire()).json()["version"] == "1.5.0"


@pytest.mark.asyncio
async def test_garde_la_derniere_version_connue_pendant_une_panne(
    github: FauxGitHub, monkeypatch: pytest.MonkeyPatch
) -> None:
    maintenant = 1000.0
    monkeypatch.setattr(module, "horloge", lambda: maintenant)
    github.pages = [[version("1.4.0")]]
    await lire()

    github.statut = 500
    maintenant += 4000
    reponse = await lire()

    assert reponse.status_code == 200
    assert reponse.json()["version"] == "1.4.0"
