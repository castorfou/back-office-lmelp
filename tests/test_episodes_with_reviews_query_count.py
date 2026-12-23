"""Le nombre de requêtes MongoDB de /api/episodes-with-reviews ne dépend pas du
nombre d'épisodes (Issue #537).

La page Livres et Auteurs charge cet endpoint à l'ouverture. Une requête par
épisode (N+1) cumule autant d'allers-retours réseau : au-delà de ~75 ms par
requête sur 190 épisodes, le timeout axios de 30 s saute.
"""

from datetime import datetime
from unittest.mock import patch

import mongomock
import pytest
from bson import ObjectId
from httpx import ASGITransport, AsyncClient


NB_EPISODES = 30


class _CountingCollection:
    """Délègue à une collection mongomock en comptant les lectures."""

    def __init__(self, collection, counter):
        self._collection = collection
        self._counter = counter

    def find(self, *args, **kwargs):
        self._counter["find"] += 1
        return self._collection.find(*args, **kwargs)

    def find_one(self, *args, **kwargs):
        self._counter["find"] += 1
        return self._collection.find_one(*args, **kwargs)

    def __getattr__(self, name):
        return getattr(self._collection, name)


@pytest.mark.asyncio
async def test_episodes_with_reviews_uses_constant_number_of_queries():
    from back_office_lmelp.app import app, mongodb_service

    db = mongomock.MongoClient().db
    counter = {"find": 0}
    episode_ids = [str(ObjectId()) for _ in range(NB_EPISODES)]

    db.episodes.insert_many(
        [
            {
                "_id": ObjectId(oid),
                "date": datetime(2025, 1, 1 + i % 28),
                "titre": f"Épisode {i}",
                "titre_corrige": None,
                "masked": False,
            }
            for i, oid in enumerate(episode_ids)
        ]
    )
    db.livresauteurs_cache.insert_many(
        [
            {
                "episode_oid": oid,
                "titre": "Livre",
                "auteur": "Auteur",
                "status": "mongo",
            }
            for oid in episode_ids[::2]
        ]
    )
    avis = [
        {"_id": ObjectId(), "episode_oid": oid, "summary": ""} for oid in episode_ids
    ]

    episodes = _CountingCollection(db.episodes, counter)
    cache = _CountingCollection(db.livresauteurs_cache, counter)

    with (
        patch(
            "back_office_lmelp.app.memory_guard.check_memory_limit", return_value=None
        ),
        patch.object(mongodb_service, "episodes_collection", episodes),
        patch.object(mongodb_service, "get_all_critical_reviews", return_value=avis),
        patch.object(
            mongodb_service,
            "get_collection",
            side_effect=lambda name: cache if name == "livresauteurs_cache" else None,
        ),
    ):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            response = await client.get("/api/episodes-with-reviews")

    assert response.status_code == 200
    body = response.json()
    assert len(body) == NB_EPISODES
    assert sum(1 for e in body if e["has_cached_books"]) == NB_EPISODES // 2
    assert counter["find"] <= 5, (
        f"{counter['find']} requêtes pour {NB_EPISODES} épisodes : N+1"
    )
