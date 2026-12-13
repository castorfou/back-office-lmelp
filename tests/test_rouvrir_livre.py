"""« Rouvrir » un livre déjà traité : la validation est défaite, le livre peut être corrigé.

Cas réel : le LLM avait extrait « Tawfik Ben Brik / Tunisie, la charge », Babelio a
suggéré « Sophie Bessis / Histoire de la Tunisie », la suggestion a été validée et a
réécrit le résumé. Une entrée `mongo` n'offrait plus aucune action.
"""

from collections.abc import Iterator
from typing import Any
from unittest.mock import MagicMock, patch

import mongomock
import pytest
from bson import ObjectId

from back_office_lmelp.services.collections_management_service import (
    CollectionsManagementService,
)
from back_office_lmelp.services.livres_auteurs_cache_service import (
    LivresAuteursCacheService,
)


EPISODE = "6b1e9cdadfc35d3f56eed257"  # pragma: allowlist secret
AVIS = ObjectId("6b1ea474dfc35d3f56eed2a0")
BOOK = ObjectId("6b1ea4eadfc35d3f56eed2da")

RESUME_CORRIGE = (
    "| Auteur | Titre | Éditeur | Critique | Note | Commentaire |\n"
    "|---|---|---|---|---|---|\n"
    "| Sophie Bessis | Histoire de la Tunisie : De Carthage à nos jours | PMR Éditions "
    "| Arnaud Viviant | 8 | Formidable. |\n"
)


@pytest.fixture
def cache() -> Iterator[Any]:
    base: Any = mongomock.MongoClient().db
    with patch(
        "back_office_lmelp.services.livres_auteurs_cache_service.mongodb_service"
    ) as service:
        service.get_collection.return_value = base.livresauteurs_cache
        yield base.livresauteurs_cache


@pytest.fixture
def entree_traitee(cache: Any) -> ObjectId:
    return ObjectId(
        cache.insert_one(
            {
                "avis_critique_id": AVIS,
                "episode_oid": EPISODE,
                "auteur": "Tawfik Ben Brik",
                "titre": "Tunisie, la charge",
                "titre_resume": "Tunisie, la charge",
                "editeur": "PMR Éditions",
                "programme": False,
                "status": "mongo",
                "suggested_author": "Sophie Bessis",
                "suggested_title": "Histoire de la Tunisie : De Carthage à nos jours",
                "validated_author": "Sophie Bessis",
                "validated_title": "Histoire de la Tunisie : De Carthage à nos jours",
                "validation_status": "validated",
                "babelio_url": "https://www.babelio.com/livres/Bessis-Histoire/1502764",
                "author_id": ObjectId(),
                "book_id": BOOK,
                "summary_corrected": True,
            }
        ).inserted_id
    )


@pytest.fixture
def service(cache: Any) -> Iterator[CollectionsManagementService]:
    mongo = MagicMock()
    mongo.get_avis_critique_by_id.return_value = {
        "_id": AVIS,
        "summary": RESUME_CORRIGE,
    }
    with patch(
        "back_office_lmelp.services.collections_management_service."
        "livres_auteurs_cache_service",
        LivresAuteursCacheService(),
    ):
        svc = CollectionsManagementService()
        svc.mongodb_service = mongo
        yield svc


def test_rouvrir_rend_au_resume_le_livre_extrait_par_le_llm(
    service: CollectionsManagementService, entree_traitee: ObjectId
) -> None:
    service.rouvrir_livre(str(entree_traitee))

    _, updates = service.mongodb_service.update_avis_critique.call_args.args
    assert (
        "| Tawfik Ben Brik | Tunisie, la charge | PMR Éditions |" in updates["summary"]
    )
    assert "Bessis" not in updates["summary"]


def test_rouvrir_remet_l_entree_a_traiter_sans_trace_de_la_validation(
    service: CollectionsManagementService, entree_traitee: ObjectId, cache: Any
) -> None:
    service.rouvrir_livre(str(entree_traitee))

    entree = cache.find_one({"_id": entree_traitee})
    assert entree["status"] == "not_found"
    assert entree["titre_resume"] == "Tunisie, la charge"
    for champ in (
        "book_id",
        "author_id",
        "validated_author",
        "validated_title",
        "validation_status",
        "suggested_author",
        "suggested_title",
        "babelio_url",
        "summary_corrected",
    ):
        assert champ not in entree


def test_rouvrir_detache_l_emission_du_livre_valide_par_erreur(
    service: CollectionsManagementService, entree_traitee: ObjectId
) -> None:
    service.rouvrir_livre(str(entree_traitee))

    service.mongodb_service.retirer_livres_de_episode.assert_called_once_with(
        EPISODE, str(AVIS), [BOOK]
    )


def test_rouvrir_refuse_un_livre_pas_encore_traite(
    service: CollectionsManagementService, entree_traitee: ObjectId, cache: Any
) -> None:
    cache.update_one({"_id": entree_traitee}, {"$set": {"status": "suggested"}})

    with pytest.raises(ValueError, match="traité"):
        service.rouvrir_livre(str(entree_traitee))
