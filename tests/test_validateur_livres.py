"""MongoDB refuse un ObjectId dans `livres.episodes` et `avis_critiques` (Issue #535).

Ni mongomock ni un mock n'appliquent les validateurs : ces tests utilisent un vrai
MongoDB local, dans une base jetable.
"""

import asyncio
import os
import uuid
from collections.abc import Iterator
from datetime import datetime
from typing import Any
from unittest.mock import AsyncMock, patch
from urllib.parse import urlsplit

import pytest
from bson import ObjectId
from pymongo import MongoClient
from pymongo.errors import PyMongoError, WriteError

from back_office_lmelp.services.mongodb_service import MongoDBService


LISTES = ("episodes", "avis_critiques")


def _url_base_jetable(nom: str) -> str:
    """URL d'une base jetable, sur un serveur local seulement (jamais la prod)."""
    url = urlsplit(os.getenv("MONGODB_URL", "mongodb://localhost:27017"))
    if url.hostname not in ("localhost", "127.0.0.1"):
        pytest.skip(f"MongoDB non local ({url.hostname})")
    return url._replace(path=f"/{nom}").geturl()


@pytest.fixture
def service() -> Iterator[MongoDBService]:
    nom = f"test_535_{uuid.uuid4().hex}"
    url = _url_base_jetable(nom)
    sonde: MongoClient = MongoClient(url, serverSelectionTimeoutMS=2000)
    try:
        sonde.admin.command("ping")
    except PyMongoError:
        sonde.close()
        if os.getenv("CI"):
            raise
        pytest.skip("MongoDB local injoignable")

    mongo = MongoDBService()
    mongo.mongo_url = url
    assert mongo.connect()
    try:
        yield mongo
    finally:
        sonde.drop_database(nom)
        sonde.close()
        mongo.disconnect()


def _livres(mongo: MongoDBService) -> Any:
    assert mongo.livres_collection is not None
    return mongo.livres_collection


@pytest.mark.parametrize("champ", LISTES)
def test_insert_d_un_objectid_refuse(service: MongoDBService, champ: str) -> None:
    service.poser_validateur_livres()

    with pytest.raises(WriteError):
        _livres(service).insert_one({champ: [ObjectId()]})


@pytest.mark.parametrize("champ", LISTES)
def test_add_to_set_d_un_objectid_refuse(service: MongoDBService, champ: str) -> None:
    _livres(service).insert_one({"_id": 1, champ: ["a"]})
    service.poser_validateur_livres()

    with pytest.raises(WriteError):
        _livres(service).update_one({"_id": 1}, {"$addToSet": {champ: ObjectId()}})


def test_chaines_et_champ_absent_acceptes(service: MongoDBService) -> None:
    service.poser_validateur_livres()

    _livres(service).insert_one({"episodes": ["a"], "avis_critiques": []})
    _livres(service).insert_one({"titre": "sans listes"})

    assert _livres(service).count_documents({}) == 2


def test_livre_deja_invalide_reste_modifiable(service: MongoDBService) -> None:
    _livres(service).insert_one({"_id": 1, "episodes": [ObjectId()]})
    service.poser_validateur_livres()

    _livres(service).update_one({"_id": 1}, {"$set": {"titre": "corrigé"}})

    assert _livres(service).find_one({"_id": 1})["titre"] == "corrigé"


def test_pose_repetee_sur_collection_existante(service: MongoDBService) -> None:
    _livres(service).insert_one({"episodes": []})

    service.poser_validateur_livres()
    service.poser_validateur_livres()

    assert service.db is not None
    options = next(service.db.list_collections(filter={"name": "livres"}))["options"]
    assert options["validationLevel"] == "moderate"
    assert options["validationAction"] == "error"


def test_ecritures_de_l_application_acceptees(service: MongoDBService) -> None:
    service.poser_validateur_livres()
    episode_oid, avis_id = str(ObjectId()), str(ObjectId())
    livre = {"titre": "Les Dissidents", "auteur_id": ObjectId()}

    livre_id = service.create_book_if_not_exists({**livre, "episodes": None})
    service.create_book_if_not_exists(
        {**livre, "episodes": [ObjectId(episode_oid)], "avis_critiques": [avis_id]}
    )
    assert _livres(service).find_one({"_id": livre_id})["episodes"] == [episode_oid]

    assert service.avis_critiques_collection is not None
    avis_oid = service.avis_critiques_collection.insert_one({}).inserted_id
    service.detacher_livres_de_episode(episode_oid, str(avis_oid))
    assert _livres(service).find_one({"_id": livre_id})["episodes"] == []


def test_fusion_avec_un_doublon_invalide(service: MongoDBService) -> None:
    from back_office_lmelp.services.duplicate_books_service import (
        DuplicateBooksService,
    )

    auteur_id, episode, avis = ObjectId(), ObjectId(), ObjectId()
    url = "https://www.babelio.com/livres/x/1"
    ids = (
        _livres(service)
        .insert_many(
            [
                {
                    "auteur_id": auteur_id,
                    "url_babelio": url,
                    "episodes": episodes,
                    "avis_critiques": avis_critiques,
                    "created_at": datetime(2026, 1, jour),
                }
                for jour, episodes, avis_critiques in (
                    (1, ["a"], []),
                    (2, [episode, str(episode)], [avis]),
                )
            ]
        )
        .inserted_ids
    )
    service.poser_validateur_livres()
    babelio = AsyncMock()
    babelio.fetch_full_title_from_url.return_value = "Titre"
    babelio.fetch_publisher_from_url.return_value = "Éditeur"

    resultat = asyncio.run(
        DuplicateBooksService(service, babelio).merge_duplicate_group(
            url, [str(i) for i in ids]
        )
    )

    assert resultat["success"]
    fusionne = _livres(service).find_one({"_id": ids[0]})
    assert sorted(fusionne["episodes"]) == sorted(["a", str(episode)])
    assert fusionne["avis_critiques"] == [str(avis)]


@pytest.mark.parametrize("erreur", [None, PyMongoError("not authorized on collMod")])
def test_demarrage_pose_le_validateur(
    erreur: Exception | None,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from back_office_lmelp import app as module

    monkeypatch.setenv("BABELIO_CACHE_ENABLED", "0")
    demarre = []

    async def demarrer() -> None:
        async with module.lifespan(module.app):
            demarre.append(True)

    with (
        patch.object(module, "mongodb_service") as mongo,
        patch("back_office_lmelp.services.cle_ecoute_service.cle_ecoute_service"),
    ):
        mongo.poser_validateur_livres.side_effect = erreur
        asyncio.run(demarrer())

    mongo.poser_validateur_livres.assert_called_once_with()
    assert demarre == [True]
    assert ("not authorized on collMod" in capsys.readouterr().out) == bool(erreur)
