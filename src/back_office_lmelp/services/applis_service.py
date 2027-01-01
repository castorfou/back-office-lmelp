"""Applis et extensions de lmelp : versions proposées à l'installation (Issue #557)."""

import logging
import re
import time
from typing import Any

import aiohttp


logger = logging.getLogger(__name__)

URL_RELEASES = "https://api.github.com/repos/castorfou/lmelp-mobile/releases"
PAGES_MAX = 3
DUREE_MEMOIRE_S = 3600  # GitHub limite les appels anonymes à 60 par heure
horloge = time.monotonic

NUMERO = re.compile(r"v(\d+)\.(\d+)\.(\d+)")


def _numero(release: dict[str, Any]) -> tuple[int, ...] | None:
    """(1, 4, 0) pour `v1.4.0` ; None pour `data-v12` ou `app-preview`."""
    trouve = NUMERO.fullmatch(release["tag_name"])
    return tuple(int(n) for n in trouve.groups()) if trouve else None


def _apk(release: dict[str, Any]) -> str | None:
    for fichier in release["assets"]:
        if fichier["name"].endswith(".apk"):
            return str(fichier["browser_download_url"])
    return None


class ApplisService:
    def __init__(self) -> None:
        self.oublier()

    def oublier(self) -> None:
        self._version_mobile: dict[str, Any] | None = None
        self._lue_a = 0.0

    async def derniere_version_mobile(self) -> dict[str, Any] | None:
        """Dernière release `vX.Y.Z` de lmelp-mobile, gardée une heure.

        La release « Latest » du dépôt est celle des données : elle ne convient pas.
        GitHub en panne : la dernière version connue, ou None.
        """
        if self._version_mobile and horloge() - self._lue_a < DUREE_MEMOIRE_S:
            return self._version_mobile
        try:
            version = await self._chercher_version_mobile()
        except (aiohttp.ClientError, TimeoutError) as e:
            logger.warning(f"Version de lmelp-mobile non lue : {type(e).__name__}: {e}")
            return self._version_mobile
        if version:
            self._version_mobile = version
            self._lue_a = horloge()
        return self._version_mobile

    async def _chercher_version_mobile(self) -> dict[str, Any] | None:
        delai = aiohttp.ClientTimeout(total=10)
        async with aiohttp.ClientSession(
            timeout=delai, raise_for_status=True
        ) as session:
            # Les releases de données s'accumulent : la dernière version de l'appli
            # peut se trouver après la première page.
            for page in range(1, PAGES_MAX + 1):
                async with session.get(
                    URL_RELEASES, params={"per_page": "100", "page": str(page)}
                ) as reponse:
                    releases = await reponse.json()
                candidates = [
                    (numero, apk, r)
                    for r in releases
                    if not r["draft"]
                    and not r["prerelease"]
                    and (numero := _numero(r))
                    and (apk := _apk(r))
                ]
                if candidates:
                    numero, apk, r = max(candidates, key=lambda c: c[0])
                    return {
                        "version": ".".join(str(n) for n in numero),
                        "publiee_le": r["published_at"],
                        "apk_url": apk,
                    }
                if not releases:
                    break
        return None


applis_service = ApplisService()
