"""La validation réécrit la ligne du résumé telle que le résumé la cite (Issue #481).

Émission du 07/09/2025 : le résumé cite « Grégory Lefloc | Peau d'ours ». La
modale de validation envoie le livre corrigé dans `auteur`/`titre` et le livre du
résumé dans `auteur_resume`/`titre_resume`. Vrai `mongodb_service` sur mongomock,
payload de la modale, données de la prod.
"""

from collections.abc import Iterator
from datetime import datetime
from typing import Any
from unittest.mock import patch

import mongomock
import pytest

from back_office_lmelp.services.collections_management_service import (
    CollectionsManagementService,
)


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
        editeurs_collection=base.editeurs,
    ):
        yield base


def test_la_validation_corrige_la_ligne_du_resume(db: Any) -> None:
    episode = str(db.episodes.insert_one({"date": datetime(2025, 9, 7)}).inserted_id)
    avis = db.avis_critiques.insert_one(
        {"episode_oid": episode, "summary": RESUME}
    ).inserted_id
    cache = db.livresauteurs_cache.insert_one(
        {
            "episode_oid": episode,
            "avis_critique_id": avis,
            "auteur": "Grégory Lefloc",
            "titre": "Peau d'ours",
            "editeur": "Seuil",
            "status": "suggested",
        }
    ).inserted_id

    CollectionsManagementService().handle_book_validation(
        {
            "cache_id": str(cache),
            "titre_resume": "Peau d'ours",
            "auteur_resume": "Grégory Lefloc",
            "episode_oid": episode,
            "avis_critique_id": str(avis),
            "auteur": "Grégory Le Floch",
            "titre": "Peau d'ourse",
            "editeur": "Seuil",
            "user_validated_author": "Grégory Le Floch",
            "user_validated_title": "Peau d'ourse",
            "user_validated_publisher": "Seuil",
        }
    )

    summary = db.avis_critiques.find_one({"_id": avis})["summary"]
    assert "| Grégory Le Floch | Peau d'ourse | Seuil |" in summary
