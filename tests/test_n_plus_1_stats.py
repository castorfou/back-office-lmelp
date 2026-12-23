"""Le nombre de requêtes MongoDB des statistiques ne dépend pas du nombre
d'émissions / d'épisodes (Issue #539).
"""

from datetime import datetime
from unittest.mock import MagicMock, patch

import mongomock
import pytest
from bson import ObjectId
from httpx import ASGITransport, AsyncClient


NB = 30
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

    def distinct(self, *a, **k):
        return self._wrap("distinct")(*a, **k)

    def __getattr__(self, name):
        return getattr(self._collection, name)


def _build_db():
    db = mongomock.MongoClient().db
    episode_ids = [ObjectId() for _ in range(NB)]
    emission_ids = [ObjectId() for _ in range(NB)]
    db.episodes.insert_many(
        [
            {"_id": oid, "date": datetime(2025, 1, 1 + i % 28), "masked": False}
            for i, oid in enumerate(episode_ids)
        ]
    )
    db.avis_critiques.insert_many(
        [
            {"episode_oid": str(oid), "summary": "**Jérôme Garcin**: avis"}
            for oid in episode_ids
        ]
    )
    db.critiques.insert_one({"nom": "Jérôme Garcin"})
    db.emissions.insert_many(
        [
            {"_id": eid, "episode_id": oid, "date": datetime(2025, 1, 1)}
            for eid, oid in zip(emission_ids, episode_ids, strict=True)
        ]
    )
    for i, (eid, oid) in enumerate(zip(emission_ids, episode_ids, strict=True)):
        # Pairs : parfait (1 livre, matché, noté). Impairs : livre non matché.
        db.avis.insert_one(
            {
                "emission_oid": str(eid),
                "livre_titre_extrait": f"Livre {i}",
                "livre_oid": str(ObjectId()) if i % 2 == 0 else None,
                "note": 8,
            }
        )
        db.livres.insert_one({"titre": f"Livre {i}", "episodes": [str(oid)]})
    return db


def test_emissions_with_problems_uses_bounded_number_of_queries():
    from back_office_lmelp.services.stats_service import StatsService

    db = _build_db()
    counter = {"n": 0}
    mongodb = MagicMock()
    mongodb.get_collection.side_effect = lambda name: _Counting(db[name], counter)

    service = StatsService()
    service.mongodb_service = mongodb

    assert service._count_emissions_with_problems() == NB // 2
    assert counter["n"] <= MAX_REQUETES, (
        f"{counter['n']} requêtes pour {NB} émissions : N+1"
    )


@pytest.mark.asyncio
async def test_critiques_manquants_uses_bounded_number_of_queries():
    from back_office_lmelp.app import app, mongodb_service

    db = _build_db()
    counter = {"n": 0}
    patches = [
        patch.object(mongodb_service, attr, _Counting(db[name], counter))
        for attr, name in {
            "episodes_collection": "episodes",
            "avis_critiques_collection": "avis_critiques",
            "critiques_collection": "critiques",
        }.items()
    ]
    for p in patches:
        p.start()
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            response = await client.get("/api/stats/critiques-manquants")
    finally:
        for p in patches:
            p.stop()

    assert response.status_code == 200
    assert response.json() == {"count": 0}
    assert counter["n"] <= MAX_REQUETES, (
        f"{counter['n']} requêtes pour {NB} épisodes : N+1"
    )
