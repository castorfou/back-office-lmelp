"""Les recherches, la fiche auteur et les cas problématiques Babelio lisent
MongoDB par lots : le nombre de requêtes ne dépend pas du nombre de résultats
(Issue #539).
"""

from datetime import datetime, timedelta
from unittest.mock import MagicMock

import mongomock
from bson import ObjectId

from back_office_lmelp.services.babelio_migration_service import (
    BabelioMigrationService,
)
from back_office_lmelp.services.mongodb_service import MongoDBService


NB = 40
MAX_REQUETES = 14


class _Counting:
    def __init__(self, collection, counter):
        self._collection = collection
        self._counter = counter

    def _wrap(self, name):
        def call(*args, **kwargs):
            self._counter["n"] += 1
            return getattr(self._collection, name)(*args, **kwargs)

        return call

    def find(self, *a, **k):
        return self._wrap("find")(*a, **k)

    def find_one(self, *a, **k):
        return self._wrap("find_one")(*a, **k)

    def count_documents(self, *a, **k):
        return self._wrap("count_documents")(*a, **k)

    def aggregate(self, *a, **k):
        return self._wrap("aggregate")(*a, **k)

    def __getattr__(self, name):
        return getattr(self._collection, name)


def _service(db, counter):
    service = MongoDBService()
    for attr, name in {
        "episodes_collection": "episodes",
        "emissions_collection": "emissions",
        "livres_collection": "livres",
        "auteurs_collection": "auteurs",
        "avis_collection": "avis",
        "editeurs_collection": "editeurs",
    }.items():
        setattr(service, attr, _Counting(db[name], counter))
    return service


def _build_db():
    """NB épisodes "Roman", chacun avec son émission, son livre "Roman", son
    auteur "Dupont", et un avis noté qui cite le livre."""
    db = mongomock.MongoClient().db
    for i in range(NB):
        episode_id, emission_id = ObjectId(), ObjectId()
        auteur_id, livre_id = ObjectId(), ObjectId()
        db.episodes.insert_one(
            {
                "_id": episode_id,
                "titre": f"Roman {i}",
                "date": datetime(2025, 1, 1) + timedelta(days=i),
            }
        )
        db.emissions.insert_one(
            {
                "_id": emission_id,
                "episode_id": episode_id,
                "date": datetime(2025, 1, 1) + timedelta(days=i),
            }
        )
        db.auteurs.insert_one({"_id": auteur_id, "nom": f"Dupont {i}"})
        db.livres.insert_one(
            {
                "_id": livre_id,
                "titre": f"Roman {i}",
                "auteur_id": auteur_id,
                "episodes": [str(episode_id)],
            }
        )
        db.avis.insert_one(
            {
                "emission_oid": str(emission_id),
                "livre_oid": str(livre_id),
                "commentaire": "Un roman",
                "note": 8,
                "auteur_nom_extrait": f"Dupont {i}",
                "livre_titre_extrait": f"Roman {i}",
            }
        )
    return db


def test_search_episodes_uses_bounded_number_of_queries():
    counter = {"n": 0}
    service = _service(_build_db(), counter)

    result = service.search_episodes("roman", limit=NB)

    assert len(result["episodes"]) == NB
    assert all(e["emission_date"] for e in result["episodes"])
    assert counter["n"] <= MAX_REQUETES, f"{counter['n']} requêtes : N+1"


def test_search_livres_uses_bounded_number_of_queries():
    counter = {"n": 0}
    service = _service(_build_db(), counter)

    result = service.search_livres("roman", limit=NB)

    assert len(result["livres"]) == NB
    assert all(livre["auteur_nom"].startswith("Dupont") for livre in result["livres"])
    assert counter["n"] <= MAX_REQUETES, f"{counter['n']} requêtes : N+1"


def test_search_emissions_uses_bounded_number_of_queries():
    counter = {"n": 0}
    service = _service(_build_db(), counter)

    # "dupont" ne matche que les auteurs : une recherche par auteur (pass 3),
    # puis les titres des livres, émission par émission
    result = service.search_emissions("dupont", limit=NB)

    assert result["total_count"] == NB
    assert len(result["emissions"]) == NB
    assert all("Dupont" in e["search_context"] for e in result["emissions"])
    assert counter["n"] <= MAX_REQUETES, f"{counter['n']} requêtes : N+1"


def test_get_auteur_with_livres_uses_bounded_number_of_queries():
    db = mongomock.MongoClient().db
    auteur_id = ObjectId()
    db.auteurs.insert_one({"_id": auteur_id, "nom": "Dupont"})
    for i in range(NB):
        episode_id = ObjectId()
        livre_id = ObjectId()
        db.livres.insert_one(
            {
                "_id": livre_id,
                "titre": f"Livre {i}",
                "auteur_id": auteur_id,
                "episodes": [str(episode_id)],
            }
        )
        db.emissions.insert_one(
            {
                "_id": ObjectId(),
                "episode_id": episode_id,
                "date": datetime(2025, 1, 1) + timedelta(days=i),
            }
        )
        db.avis.insert_one({"livre_oid": str(livre_id), "note": 6 + i % 3})
    counter = {"n": 0}
    service = _service(db, counter)
    # mongomock gère $lookup ; le compteur ne voit que l'appel d'agrégation
    result = service.get_auteur_with_livres(str(auteur_id))

    assert result is not None
    assert result["nombre_oeuvres"] == NB
    assert all(len(livre["emissions"]) == 1 for livre in result["livres"])
    assert all(livre["note_moyenne"] is not None for livre in result["livres"])
    assert counter["n"] <= MAX_REQUETES, f"{counter['n']} requêtes : N+1"


def test_get_problematic_cases_uses_bounded_number_of_queries():
    db = mongomock.MongoClient().db
    for _ in range(NB):
        livre_id = ObjectId()
        db.livres.insert_one(
            {"_id": livre_id, "titre": "Livre", "auteur_id": ObjectId()}
        )
        db.babelio_problematic_cases.insert_one(
            {"type": "livre", "livre_id": str(livre_id), "titre_attendu": "Livre"}
        )
    counter = {"n": 0}
    mongodb = MagicMock()
    mongodb.db = {
        name: _Counting(db[name], counter)
        for name in ("babelio_problematic_cases", "livres")
    }
    service = BabelioMigrationService(mongodb, MagicMock())

    cases = service.get_problematic_cases()

    assert len(cases) == NB
    assert counter["n"] <= MAX_REQUETES, f"{counter['n']} requêtes : N+1"
