"""Le nombre de requêtes MongoDB de /api/avis/by-emission/{id} ne dépend pas du
nombre d'avis ni de livres de l'émission (Issue #539).
"""

from contextlib import ExitStack
from unittest.mock import patch

import mongomock
import pytest
from bson import ObjectId
from httpx import ASGITransport, AsyncClient


NB = 20
MAX_REQUETES = 15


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

    def __getattr__(self, name):
        return getattr(self._collection, name)


def _build_db():
    db = mongomock.MongoClient().db
    episode_id = ObjectId()
    emission_id = ObjectId()
    avis_critique_id = ObjectId()
    editeur_id = ObjectId()
    db.editeurs.insert_one({"_id": editeur_id, "nom": "Gallimard"})
    db.avis_critiques.insert_one({"_id": avis_critique_id, "summary": ""})
    db.emissions.insert_one(
        {
            "_id": emission_id,
            "episode_id": episode_id,
            "avis_critique_id": avis_critique_id,
        }
    )
    critiques = [ObjectId() for _ in range(3)]
    for i, oid in enumerate(critiques):
        db.critiques.insert_one({"_id": oid, "nom": f"Critique {i}"})

    for i in range(NB):
        auteur_id = ObjectId()
        livre_id = ObjectId()
        db.auteurs.insert_one({"_id": auteur_id, "nom": f"Auteur {i}"})
        db.livres.insert_one(
            {
                "_id": livre_id,
                "titre": f"Livre {i}",
                "auteur_id": auteur_id,
                "editeur_id": editeur_id,
                "episodes": [str(episode_id)],
            }
        )
        if i < NB // 2:  # la moitié des livres est citée par un avis
            db.avis.insert_one(
                {
                    "emission_oid": str(emission_id),
                    "livre_oid": str(livre_id),
                    "critique_oid": str(critiques[i % 3]),
                    "livre_titre_extrait": f"Livre {i}",
                    "note": 8,
                    "match_phase": 1,
                }
            )
    return db, emission_id


@pytest.mark.asyncio
async def test_avis_by_emission_uses_bounded_number_of_queries():
    from back_office_lmelp.app import app, mongodb_service

    db, emission_id = _build_db()
    counter = {"n": 0}
    names = {
        "avis_collection": "avis",
        "livres_collection": "livres",
        "auteurs_collection": "auteurs",
        "critiques_collection": "critiques",
        "emissions_collection": "emissions",
        "avis_critiques_collection": "avis_critiques",
        "editeurs_collection": "editeurs",
    }
    with ExitStack() as stack:
        for attr, name in names.items():
            stack.enter_context(
                patch.object(mongodb_service, attr, _Counting(db[name], counter))
            )
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            response = await client.get(f"/api/avis/by-emission/{emission_id}")

    assert response.status_code == 200
    body = response.json()
    assert len(body["avis"]) == NB // 2
    first = body["avis"][0]
    assert first["livre_titre"].startswith("Livre")
    assert first["auteur_nom"].startswith("Auteur")
    assert first["editeur"] == "Gallimard"
    assert first["critique_nom"].startswith("Critique")
    non_cites = body["matching_stats"]["livres_mongo_non_cites"]
    assert len(non_cites) == NB // 2
    assert all(n["auteur"].startswith("Auteur") for n in non_cites)
    assert counter["n"] <= MAX_REQUETES, (
        f"{counter['n']} requêtes pour {NB} livres : N+1"
    )
