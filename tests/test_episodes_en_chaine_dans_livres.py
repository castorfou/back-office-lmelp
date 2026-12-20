"""`livres.episodes` ne contient que des chaînes (Issue #485).

« Traiter » une entrée `verified` écrivait l'épisode en ObjectId, en doublon de la
chaîne ajoutée à la validation : 9 livres de la prod, sur deux épisodes. Vrais
services sur mongomock : un mock de `mongodb_service` ne voit pas le type écrit.
"""

from collections.abc import Iterator
from datetime import datetime
from typing import Any
from unittest.mock import patch

import mongomock
import pytest
from bson import ObjectId


EPISODE_OID = "6a9d98080653c80b881510be"  # pragma: allowlist secret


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


def _types_des_episodes(db: Any) -> set[str]:
    return {type(e).__name__ for livre in db.livres.find() for e in livre["episodes"]}


def _entree_verified(db: Any, titre: str = "Les Dissidents") -> ObjectId:
    avis = db.avis_critiques.insert_one(
        {"episode_oid": EPISODE_OID, "summary": "x"}
    ).inserted_id
    return db.livresauteurs_cache.insert_one(  # type: ignore[no-any-return]
        {
            "avis_critique_id": avis,
            "episode_oid": EPISODE_OID,
            "auteur": "Joncour Serge",
            "titre": titre,
            "editeur": "Flammarion",
            "status": "verified",
            "created_at": datetime(2026, 9, 6),
        }
    ).inserted_id


def test_traiter_une_entree_verifiee_ecrit_l_episode_en_chaine(db: Any) -> None:
    from back_office_lmelp.services.collections_management_service import (
        collections_management_service,
    )

    cache_id = _entree_verified(db)

    collections_management_service.auto_process_verified_books(cache_id=str(cache_id))

    assert db.livres.count_documents({}) == 1
    assert _types_des_episodes(db) == {"str"}


def _livre(db: Any, episodes: list[Any]) -> dict[str, Any]:
    auteur = db.auteurs.insert_one({"nom": "Serge Joncour"}).inserted_id
    return {
        "titre": "Les Dissidents",
        "auteur_id": auteur,
        "editeur": "Flammarion",
        "episodes": episodes,
        "avis_critiques": [],
    }


def test_un_livre_cree_avec_un_episode_objectid_garde_une_chaine(db: Any) -> None:
    from back_office_lmelp.services.mongodb_service import mongodb_service

    mongodb_service.create_book_if_not_exists(_livre(db, [ObjectId(EPISODE_OID)]))

    assert db.livres.find_one()["episodes"] == [EPISODE_OID]


def test_un_episode_objectid_ajoute_a_un_livre_existant_devient_une_chaine(
    db: Any,
) -> None:
    """Prod : « Ça raconte Sarah », déjà lié à trois épisodes en chaîne."""
    from back_office_lmelp.services.mongodb_service import mongodb_service

    autre = "678ccf84a414f2298877826b"  # pragma: allowlist secret
    mongodb_service.create_book_if_not_exists(_livre(db, [autre]))

    livre = _livre(db, [ObjectId(EPISODE_OID)])
    livre["auteur_id"] = db.livres.find_one()["auteur_id"]
    mongodb_service.create_book_if_not_exists(livre)

    assert db.livres.count_documents({}) == 1
    assert db.livres.find_one()["episodes"] == [autre, EPISODE_OID]


def test_traiter_une_entree_verifiee_ecrit_l_avis_critique_en_chaine(db: Any) -> None:
    """Issue #533 : l'avis critique aussi est écrit en chaîne."""
    from back_office_lmelp.services.collections_management_service import (
        collections_management_service,
    )

    cache_id = _entree_verified(db)

    collections_management_service.auto_process_verified_books(cache_id=str(cache_id))

    avis_id = str(db.avis_critiques.find_one()["_id"])
    assert db.livres.find_one()["avis_critiques"] == [avis_id]


def test_la_recherche_rend_un_livre_dont_les_references_sont_des_objectid(
    db: Any,
) -> None:
    """Issue #533 : ces livres déjà en base faisaient échouer /api/search en 500."""
    from back_office_lmelp.services.mongodb_service import mongodb_service

    avis = ObjectId()
    livre = _livre(db, [ObjectId(EPISODE_OID)])
    livre["avis_critiques"] = [avis]
    db.livres.insert_one(livre)

    trouve = mongodb_service.search_livres("dissidents")["livres"][0]

    assert trouve["episodes"] == [EPISODE_OID]
    assert trouve["avis_critiques"] == [str(avis)]
