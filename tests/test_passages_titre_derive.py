"""Le titre du résumé dérive du titre validé : le livre garde son identité (Issue #481).

Émission du 07/09/2025 : le résumé cite « Grégory Lefloc | Peau d'ours » ; le
livre en base est « Peau d'ourse » de « Grégory Le Floch », validé et lié à
l'épisode. La correction des passages affichait les noms du résumé, sans id de
livre. Routes réelles, vrai `mongodb_service` sur mongomock, données de la prod.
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
    "## 2. COUPS DE CŒUR DES CRITIQUES du 7 septembre 2025\n\n"
    "| Auteur | Titre | Éditeur | Critique | Note | Commentaire |\n"
    "|--------|-------|---------|----------|------|-------------|\n"
    "| Grégory Lefloc | Peau d'ours | Seuil | Elisabeth Philippe | 9.0 | Singulier |\n"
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


def test_le_livre_du_resume_retrouve_son_livre_en_base(
    client: TestClient, db: Any
) -> None:
    episode = str(db.episodes.insert_one({"date": datetime(2025, 9, 7)}).inserted_id)
    auteur = db.auteurs.insert_one({"nom": "Grégory Le Floch"}).inserted_id
    livre = db.livres.insert_one(
        {"titre": "Peau d'ourse", "auteur_id": auteur, "episodes": [episode]}
    ).inserted_id
    db.livresauteurs_cache.insert_one(
        {
            "episode_oid": episode,
            "book_id": livre,
            "auteur": "Grégory Le Floch",
            "titre": "Peau d'ourse",
            "validated_title": "Peau d'ourse",
        }
    )
    db.avis_critiques.insert_one(
        {"episode_oid": episode, "summary": RESUME, "livres_ecartes": []}
    )
    assert isinstance(livre, ObjectId)

    etat = client.get(f"/api/episodes/{episode}/passages?segments=false").json()

    [livre_sans_passage] = etat["sans_passage"]
    assert livre_sans_passage["livre_id"] == str(livre)
    assert livre_sans_passage["titre"] == "Peau d'ourse"
    assert livre_sans_passage["auteur"] == "Grégory Le Floch"


def test_le_titre_du_resume_garde_en_cache_relie_le_livre_sans_ressemblance(
    client: TestClient, db: Any
) -> None:
    """Issue #482 : le titre du résumé s'éloigne trop du titre validé pour que
    la ressemblance suffise ; le cache le garde dans `titre_resume`."""
    episode = str(db.episodes.insert_one({"date": datetime(2025, 9, 7)}).inserted_id)
    auteur = db.auteurs.insert_one({"nom": "Grégory Le Floch"}).inserted_id
    livre = db.livres.insert_one(
        {"titre": "Kichta", "auteur_id": auteur, "episodes": []}
    ).inserted_id
    db.livresauteurs_cache.insert_one(
        {
            "episode_oid": episode,
            "book_id": livre,
            "auteur": "Grégory Le Floch",
            "titre": "Kichta",
            "titre_resume": "Peau d'ours",
            "validated_title": "Kichta",
        }
    )
    db.avis_critiques.insert_one(
        {"episode_oid": episode, "summary": RESUME, "livres_ecartes": []}
    )

    etat = client.get(f"/api/episodes/{episode}/passages?segments=false").json()

    [livre_sans_passage] = etat["sans_passage"]
    assert livre_sans_passage["livre_id"] == str(livre)
    assert livre_sans_passage["titre"] == "Kichta"
    assert livre_sans_passage["auteur"] == "Grégory Le Floch"
