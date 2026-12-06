"""Nombre de requêtes MongoDB de la lecture des Passages (Issue #482).

Le repli par l'auteur lit tous les auteurs d'un coup (jamais un par livre) et le
résumé n'est relu qu'une fois par lecture. Routes réelles, vrai `mongodb_service`
sur mongomock dont les collections comptent leurs lectures.
"""

from collections import Counter
from collections.abc import Iterator
from datetime import datetime
from typing import Any
from unittest.mock import patch

import mongomock
import pytest
from fastapi.testclient import TestClient


AUTEURS = ["Ramsès Kéfi", "Anne Martin", "Paul Durand", "Lise Morel", "Jean Petit"]


def _resume() -> str:
    lignes = "".join(
        f"| {auteur} | {i} titre du résumé | Seuil | Bon livre | 7.0 | 1 | | |\n"
        for i, auteur in enumerate(AUTEURS)
    )
    return (
        "## 1. LIVRES DISCUTÉS AU PROGRAMME du 7 décembre 2025\n\n"
        "| Auteur | Titre | Éditeur | Avis détaillés des critiques | Note moyenne | Nb critiques | Coup de cœur | Chroniqueurs |\n"
        "|--------|-------|---------|------------------------------|--------------|--------------|--------------|-------------|\n"
        + lignes
    )


class _Compteur:
    """Une collection mongomock qui compte ses lectures."""

    def __init__(self, collection: Any, nom: str, appels: Counter[str]) -> None:
        self._collection = collection
        self._nom = nom
        self._appels = appels

    def __getattr__(self, nom: str) -> Any:
        attribut = getattr(self._collection, nom)
        if nom in ("find", "find_one", "aggregate", "count_documents"):

            def compte(*args: Any, **kwargs: Any) -> Any:
                self._appels[self._nom] += 1
                return attribut(*args, **kwargs)

            return compte
        return attribut


@pytest.fixture
def appels() -> Counter[str]:
    return Counter()


@pytest.fixture
def db(appels: Counter[str]) -> Iterator[Any]:
    from back_office_lmelp.services.mongodb_service import mongodb_service

    base: Any = mongomock.MongoClient().db
    with (
        patch.multiple(
            mongodb_service,
            db=base,
            episodes_collection=base.episodes,
            avis_critiques_collection=base.avis_critiques,
            livresauteurs_cache_collection=base.livresauteurs_cache,
            livres_collection=base.livres,
            auteurs_collection=base.auteurs,
        ),
        patch.object(
            mongodb_service,
            "get_collection",
            lambda nom: _Compteur(base[nom], nom, appels),
        ),
    ):
        yield base


@pytest.fixture
def client(db: Any) -> TestClient:
    from back_office_lmelp.app import app

    return TestClient(app)


@pytest.fixture
def emission(db: Any) -> str:
    """Cinq livres traités dont aucun titre ne ressemble à celui du résumé."""
    episode = str(db.episodes.insert_one({"date": datetime(2025, 12, 7)}).inserted_id)
    db.avis_critiques.insert_one(
        {"episode_oid": episode, "summary": _resume(), "livres_ecartes": []}
    )
    for i, nom in enumerate(AUTEURS):
        auteur = db.auteurs.insert_one({"nom": nom}).inserted_id
        livre = db.livres.insert_one(
            {"titre": f"Roman numéro {i}", "auteur_id": auteur, "episodes": [episode]}
        ).inserted_id
        db.livresauteurs_cache.insert_one(
            {
                "episode_oid": episode,
                "book_id": livre,
                "auteur": nom,
                "titre": f"Roman numéro {i}",
                "status": "mongo",
            }
        )
    return episode


def test_les_livres_se_relient_par_l_auteur_sans_lecture_des_auteurs_par_livre(
    client: TestClient, emission: str, appels: Counter[str]
) -> None:
    etat = client.get(f"/api/episodes/{emission}/passages?segments=false").json()

    assert all(ligne["livre_id"] for ligne in etat["sans_passage"])
    assert len(etat["sans_passage"]) == len(AUTEURS)
    # une lecture pour le repli, une pour l'affichage : plus une par livre (6 avant)
    assert appels["auteurs"] <= 2


def test_le_resume_n_est_lu_qu_une_fois_par_lecture(
    client: TestClient, emission: str, appels: Counter[str]
) -> None:
    client.get(f"/api/episodes/{emission}/passages?segments=false")

    assert appels["avis_critiques"] == 1
