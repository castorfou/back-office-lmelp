"""`titre_resume` : le titre de la ligne du résumé, écrit une fois (Issue #482)."""

from collections.abc import Iterator
from typing import Any
from unittest.mock import patch

import mongomock
import pytest
from bson import ObjectId

from back_office_lmelp.services.livres_auteurs_cache_service import (
    LivresAuteursCacheService,
)


AVIS = ObjectId("68bddf38d79eae6a485abdaf")


@pytest.fixture
def cache() -> Iterator[Any]:
    base: Any = mongomock.MongoClient().db
    with patch(
        "back_office_lmelp.services.livres_auteurs_cache_service.mongodb_service"
    ) as service:
        service.get_collection.return_value = base.livresauteurs_cache
        yield base.livresauteurs_cache


def _livre(**champs: Any) -> dict[str, Any]:
    return {
        "episode_oid": "68bd9ed3582cf994fb66f1d6",  # pragma: allowlist secret
        "auteur": "Grégory Le Floch",
        "titre": "Peau d'ours",
        "status": "verified",
        **champs,
    }


def test_le_titre_du_resume_est_garde_a_la_creation(cache: Any) -> None:
    cache_id = LivresAuteursCacheService().create_cache_entry(AVIS, _livre())

    assert cache.find_one({"_id": cache_id})["titre_resume"] == "Peau d'ours"


def test_le_titre_du_resume_fourni_prime_sur_le_titre(cache: Any) -> None:
    cache_id = LivresAuteursCacheService().create_cache_entry(
        AVIS, _livre(titre="Peau d'ourse", titre_resume="Peau d'ours")
    )

    entree = cache.find_one({"_id": cache_id})
    assert entree["titre"] == "Peau d'ourse"
    assert entree["titre_resume"] == "Peau d'ours"


def test_le_titre_du_resume_ne_change_plus_ensuite(cache: Any) -> None:
    service = LivresAuteursCacheService()
    cache_id = service.create_cache_entry(AVIS, _livre())

    service.create_cache_entry(AVIS, _livre(titre_resume="Autre titre"))

    assert cache.find_one({"_id": cache_id})["titre_resume"] == "Peau d'ours"
