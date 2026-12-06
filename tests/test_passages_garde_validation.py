"""Garde de la validation des Passages (Issue #482).

Un Passage ne se fige que sur un livre traité (relié à `livres`), et une émission
ne se valide que si tous ses Passages sont figés. Chaque livre compte pour un
Passage, même quand plusieurs partagent les mêmes bornes. Routes réelles, vrai
`mongodb_service` sur mongomock, émission du 07/12/2025 (données de la prod).
"""

from collections.abc import Iterator
from datetime import datetime
from typing import Any
from unittest.mock import patch

import mongomock
import pytest
from bson import ObjectId
from fastapi.testclient import TestClient


RESUME = (
    "## 1. LIVRES DISCUTÉS AU PROGRAMME du 7 décembre 2025\n\n"
    "| Auteur | Titre | Éditeur | Avis détaillés des critiques | Note moyenne | Nb critiques | Coup de cœur | Chroniqueurs |\n"
    "|--------|-------|---------|------------------------------|--------------|--------------|--------------|-------------|\n"
    "| Ramsès Kéfi | Quatre jours sans ma mère | Grasset | Bon livre | 7.0 | 1 | | |\n"
    "| Autre Auteur | Un autre livre | Seuil | Bon livre | 7.0 | 1 | | |\n"
    "| Inconnu Total | Livre jamais traité | Seuil | Bon livre | 7.0 | 1 | | |\n"
)


@pytest.fixture
def db() -> Iterator[Any]:
    from back_office_lmelp.services.mongodb_service import mongodb_service

    base: Any = mongomock.MongoClient().db
    with patch.multiple(
        mongodb_service,
        db=base,
        episodes_collection=base.episodes,
        avis_critiques_collection=base.avis_critiques,
        livresauteurs_cache_collection=base.livresauteurs_cache,
        livres_collection=base.livres,
        auteurs_collection=base.auteurs,
    ):
        yield base


@pytest.fixture
def client(db: Any) -> TestClient:
    from back_office_lmelp.app import app

    return TestClient(app)


def _livre_traite(db: Any, episode: str, titre: str, auteur: str) -> ObjectId:
    auteur_id = db.auteurs.insert_one({"nom": auteur}).inserted_id
    livre = db.livres.insert_one(
        {"titre": titre, "auteur_id": auteur_id, "episodes": [episode]}
    ).inserted_id
    db.livresauteurs_cache.insert_one(
        {
            "episode_oid": episode,
            "book_id": livre,
            "auteur": auteur,
            "titre": titre,
            "status": "mongo",
        }
    )
    return livre  # type: ignore[no-any-return]


def _passage(db: Any, episode: str, titre: str, debut_s: int, **champs: Any) -> str:
    return str(
        db.passages.insert_one(
            {
                "episode_oid": episode,
                "titre": titre,
                "livre_oid": None,
                "debut_ms": debut_s * 1000,
                "fin_ms": (debut_s + 60) * 1000,
                "origine": "auto",
                "supprime": False,
                **champs,
            }
        ).inserted_id
    )


@pytest.fixture
def emission(db: Any) -> str:
    episode = str(db.episodes.insert_one({"date": datetime(2025, 12, 7)}).inserted_id)
    db.avis_critiques.insert_one(
        {"episode_oid": episode, "summary": RESUME, "livres_ecartes": []}
    )
    db.episode_segments.insert_one(
        {
            "episode_oid": episode,
            "segments": [{"debut_ms": 0, "fin_ms": 600000, "texte": "texte"}],
        }
    )
    return episode


def test_un_passage_non_relie_a_un_livre_traite_ne_se_fige_pas(
    client: TestClient, db: Any, emission: str
) -> None:
    """Le cas de la prod : « 4 jours sans ma mère » figé sans livre traité."""
    passage = _passage(db, emission, "Livre jamais traité", 100)

    reponse = client.post(f"/api/passages/{passage}/figer")

    assert reponse.status_code == 422
    assert "Livre jamais traité" in reponse.json()["detail"]
    assert not db.passages.find_one({"_id": ObjectId(passage)}).get("fige")


def _deux_livres_traites(db: Any, emission: str) -> tuple[ObjectId, ObjectId]:
    return (
        _livre_traite(db, emission, "Quatre jours sans ma mère", "Ramsès Kéfi"),
        _livre_traite(db, emission, "Un autre livre", "Autre Auteur"),
    )


def test_l_emission_ne_se_valide_pas_tant_que_des_passages_ne_sont_pas_figes(
    client: TestClient, db: Any, emission: str
) -> None:
    quatre, autre = _deux_livres_traites(db, emission)
    _passage(
        db, emission, "Quatre jours sans ma mère", 100, livre_oid=str(quatre), fige=True
    )
    _passage(db, emission, "Un autre livre", 300, livre_oid=str(autre))

    reponse = client.post(f"/api/episodes/{emission}/passages/validation")

    assert reponse.status_code == 422
    assert "1 Passage figé sur 2" in reponse.json()["detail"]
    assert not db.episodes.find_one({"_id": ObjectId(emission)}).get(
        "passages_valides_le"
    )


def test_l_emission_se_valide_quand_tous_les_passages_sont_figes(
    client: TestClient, db: Any, emission: str
) -> None:
    quatre, autre = _deux_livres_traites(db, emission)
    _passage(
        db, emission, "Quatre jours sans ma mère", 100, livre_oid=str(quatre), fige=True
    )
    _passage(db, emission, "Un autre livre", 300, livre_oid=str(autre), fige=True)

    reponse = client.post(f"/api/episodes/{emission}/passages/validation")

    assert reponse.status_code == 200
    assert reponse.json()["valide"] is True


def _passages_partages(
    db: Any, emission: str, reference_figee: bool, suiveur_fige: bool
) -> None:
    quatre, autre = _deux_livres_traites(db, emission)
    _passage(
        db, emission, "Un autre livre", 100, livre_oid=str(autre), fige=reference_figee
    )
    _passage(
        db,
        emission,
        "Quatre jours sans ma mère",
        100,
        livre_oid=str(quatre),
        partage_avec="Un autre livre",
        fige=suiveur_fige,
    )


def test_deux_livres_qui_partagent_leurs_bornes_comptent_pour_deux_passages(
    client: TestClient, db: Any, emission: str
) -> None:
    """Figer la référence fige aussi le livre qui la partage."""
    _passages_partages(db, emission, reference_figee=True, suiveur_fige=False)

    reponse = client.post(f"/api/episodes/{emission}/passages/validation")

    assert reponse.status_code == 200


def test_le_livre_partage_n_est_pas_fige_si_sa_reference_ne_l_est_pas(
    client: TestClient, db: Any, emission: str
) -> None:
    """Prod, 29/10/2023 : le suiveur est figé mais pas la référence."""
    _passages_partages(db, emission, reference_figee=False, suiveur_fige=True)

    reponse = client.post(f"/api/episodes/{emission}/passages/validation")

    assert reponse.status_code == 422
    assert "0 Passage figé sur 2" in reponse.json()["detail"]
