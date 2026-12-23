"""Le nombre de requêtes MongoDB de /api/emissions et de
/api/episodes-with-avis-critiques ne dépend pas du nombre d'épisodes (Issue #539).

Une requête par élément (N+1) cumule autant d'allers-retours réseau vers une base
distante : à 80 ms par requête, 190 émissions dépassent le timeout de 30 s.
"""

from datetime import datetime
from unittest.mock import patch

import mongomock
import pytest
from bson import ObjectId
from httpx import ASGITransport, AsyncClient


NB = 30
MAX_REQUETES = 25  # borne constante, très inférieure aux ~6 x NB d'origine


class _Counting:
    """Délègue à une collection mongomock en comptant les lectures."""

    def __init__(self, collection, counter):
        self._collection = collection
        self._counter = counter

    def _count(self):
        self._counter["n"] += 1

    def find(self, *args, **kwargs):
        self._count()
        return self._collection.find(*args, **kwargs)

    def find_one(self, *args, **kwargs):
        self._count()
        return self._collection.find_one(*args, **kwargs)

    def count_documents(self, *args, **kwargs):
        self._count()
        return self._collection.count_documents(*args, **kwargs)

    def distinct(self, *args, **kwargs):
        self._count()
        return self._collection.distinct(*args, **kwargs)

    def aggregate(self, *args, **kwargs):
        self._count()
        return self._collection.aggregate(*args, **kwargs)

    def __getattr__(self, name):
        return getattr(self._collection, name)


def _build_db():
    db = mongomock.MongoClient().db
    episode_ids = [ObjectId() for _ in range(NB)]
    avis_ids = [ObjectId() for _ in range(NB)]
    emission_ids = [ObjectId() for _ in range(NB)]
    summary = "## 1. LIVRES DISCUTÉS AU PROGRAMME\n"

    db.episodes.insert_many(
        [
            {
                "_id": oid,
                "date": datetime(2025, 1, 1 + i % 28),
                "titre": f"Épisode {i}",
                "titre_corrige": None,
                "duree": 3000,
                "masked": False,
            }
            for i, oid in enumerate(episode_ids)
        ]
    )
    db.avis_critiques.insert_many(
        [
            {"_id": aid, "episode_oid": str(oid), "summary": summary}
            for aid, oid in zip(avis_ids, episode_ids, strict=True)
        ]
    )
    db.emissions.insert_many(
        [
            {
                "_id": eid,
                "episode_id": oid,
                "avis_critique_id": aid,
                "date": datetime(2025, 1, 1 + i % 28),
                "duree": 3000,
                "animateur_id": None,
                "avis_ids": [],
            }
            for i, (eid, oid, aid) in enumerate(
                zip(emission_ids, episode_ids, avis_ids, strict=True)
            )
        ]
    )
    # Une émission sur deux a un avis extrait, matché, noté, avec son livre
    for i, (eid, oid) in enumerate(zip(emission_ids, episode_ids, strict=True)):
        if i % 2:
            continue
        db.avis.insert_one(
            {
                "emission_oid": str(eid),
                "livre_titre_extrait": f"Livre {i}",
                "livre_oid": str(ObjectId()),
                "note": 8,
            }
        )
        db.livres.insert_one({"titre": f"Livre {i}", "episodes": [str(oid)]})
    return db


def _patches(db, counter):
    from back_office_lmelp.app import mongodb_service

    names = {
        "episodes_collection": db.episodes,
        "avis_critiques_collection": db.avis_critiques,
        "emissions_collection": db.emissions,
        "avis_collection": db.avis,
        "livres_collection": db.livres,
        "critiques_collection": db.critiques,
    }
    return [
        patch.object(mongodb_service, attr, _Counting(coll, counter))
        for attr, coll in names.items()
    ]


@pytest.mark.asyncio
async def test_emissions_uses_bounded_number_of_queries():
    from contextlib import ExitStack

    from back_office_lmelp.app import app

    db = _build_db()
    counter = {"n": 0}

    with ExitStack() as stack:
        stack.enter_context(
            patch(
                "back_office_lmelp.app.memory_guard.check_memory_limit",
                return_value=None,
            )
        )
        for p in _patches(db, counter):
            stack.enter_context(p)
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            response = await client.get("/api/emissions")

    assert response.status_code == 200
    body = response.json()
    assert len(body) == NB
    assert all(e["episode"] is not None and e["has_avis_critique"] for e in body)
    badges = [e["badge_status"] for e in body]
    assert badges.count("perfect") == NB // 2
    assert badges.count("no_avis") == NB // 2
    assert counter["n"] <= MAX_REQUETES, (
        f"{counter['n']} requêtes pour {NB} émissions : N+1"
    )


@pytest.mark.asyncio
async def test_episodes_with_avis_critiques_uses_bounded_number_of_queries():
    from contextlib import ExitStack

    from back_office_lmelp.app import app

    db = _build_db()
    counter = {"n": 0}

    with ExitStack() as stack:
        for p in _patches(db, counter):
            stack.enter_context(p)
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            response = await client.get("/api/episodes-with-avis-critiques")

    assert response.status_code == 200
    assert len(response.json()) == NB
    assert counter["n"] <= MAX_REQUETES, (
        f"{counter['n']} requêtes pour {NB} épisodes : N+1"
    )
