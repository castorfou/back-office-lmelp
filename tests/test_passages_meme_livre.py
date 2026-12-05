"""Un livre cité deux fois dans une émission a deux Passages (Issue #469).

Émission du 25/03/2012 : *Electrochocs* est le coup de cœur d'Olivia, puis de
Michel, et celui de Patricia (*Le condottière*) s'intercale. Les deux avis sont
à deux endroits de l'audio : le livre a deux Passages, un par critique. Routes
réelles, vrai `mongodb_service` sur mongomock, données de la prod.
"""

import json
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from unittest.mock import patch

import mongomock
import pytest
from bson import ObjectId
from fastapi.testclient import TestClient


FIXTURES = Path(__file__).parent / "fixtures" / "passages"
TEMOIN = json.loads((FIXTURES / "temoin_2012-03-25.json").read_text())
# bornes réelles de l'émission (ms) : Olivia, puis Patricia entre les deux avis
OLIVIA = (3_120_320, 3_195_040)
CONDOTTIERE = (3_195_040, 3_213_000)


@pytest.fixture
def db() -> Iterator[Any]:
    from back_office_lmelp.services.mongodb_service import mongodb_service

    base: Any = mongomock.MongoClient().db
    collections: dict[str, Any] = {
        "db": base,
        "episodes_collection": base.episodes,
        "avis_critiques_collection": base.avis_critiques,
        "livresauteurs_cache_collection": base.livresauteurs_cache,
        "livres_collection": base.livres,
    }
    with patch.multiple(mongodb_service, **collections):
        yield base


@pytest.fixture
def client(db: Any) -> TestClient:
    from back_office_lmelp.app import app

    return TestClient(app)


@pytest.fixture
def emission(db: Any) -> dict[str, str]:
    """L'émission après la correction d'Olivia et de Patricia ; Michel reste
    à placer. « Electrochoc » (Michel) et « Electrochocs » (Olivia) sont le
    même livre en base."""
    from back_office_lmelp.services.passages_service import passages_service

    episode = str(
        db.episodes.insert_one(
            {"titre": "Le Masque", "date": datetime(2012, 3, 25)}
        ).inserted_id
    )
    livre = str(
        db.livres.insert_one(
            {"titre": "Electrochocs", "episodes": [episode]}
        ).inserted_id
    )
    db.livresauteurs_cache.insert_one(
        {"episode_oid": episode, "book_id": ObjectId(livre), "titre": "Electrochoc"}
    )
    db.avis_critiques.insert_one(
        {"episode_oid": episode, "summary": TEMOIN["resume"], "livres_ecartes": []}
    )
    whisper = {
        "transcription": [
            {"offsets": {"from": debut, "to": fin}, "text": texte}
            for debut, fin, texte in TEMOIN["segments"]
        ]
    }
    passages_service.enregistrer_segments(episode, whisper)
    db.passages.delete_many({})  # le repérage est faux ici : on part des corrections
    for titre, livre_oid, (debut, fin) in (
        ("Electrochocs", livre, OLIVIA),
        ("Le condottière", None, CONDOTTIERE),
    ):
        db.passages.insert_one(
            {
                "episode_oid": episode,
                "titre": titre,
                "livre_oid": livre_oid,
                "debut_ms": debut,
                "fin_ms": fin,
                "origine": "corrige",
                "supprime": False,
                "fige": True,
                "updated_at": datetime.now(UTC),
            }
        )
    return {"episode": episode, "livre": livre}


def lire(client: TestClient, episode: str) -> dict[str, Any]:
    return dict(client.get(f"/api/episodes/{episode}/passages?segments=false").json())


def test_le_second_avis_du_livre_reste_a_placer(
    client: TestClient, emission: dict[str, str]
) -> None:
    etat = lire(client, emission["episode"])

    restants = [s for s in etat["sans_passage"] if s["livre_id"] == emission["livre"]]
    assert [s["critique"] for s in restants] == ["Michel Crépu"]


def test_deposer_le_second_avis_donne_deux_passages_au_livre(
    client: TestClient, emission: dict[str, str]
) -> None:
    episode = emission["episode"]
    trou = lire(client, episode)
    debut = CONDOTTIERE[1]
    fin = trou["segments"][-1][1] if trou["segments"] else TEMOIN["segments"][-1][1]

    reponse = client.post(
        f"/api/episodes/{episode}/passages",
        json={
            "titre": "Electrochoc",
            "critique": "Michel Crépu",
            "debut_ms": debut,
            "fin_ms": fin,
        },
    )

    assert reponse.status_code == 200, reponse.text
    etat = lire(client, episode)
    du_livre = [p for p in etat["passages"] if p["livre_id"] == emission["livre"]]
    assert [p["debut_ms"] for p in du_livre] == [OLIVIA[0], debut]
    assert [p["critique"] for p in du_livre] == [
        "Olivia de Lamberterie",
        "Michel Crépu",
    ]
    assert all(p["partage_avec"] is None for p in du_livre)
    assert not [s for s in etat["sans_passage"] if s["livre_id"] == emission["livre"]]


def test_le_reperage_ne_partage_jamais_un_passage_avec_lui_meme(
    client: TestClient, db: Any
) -> None:
    """Le repérage voit l'appel d'Olivia (1 s) puis le reste : sans clé de
    citation, le Passage court se partageait avec un Passage du même livre."""
    from back_office_lmelp.services.passages_service import passages_service

    episode = str(
        db.episodes.insert_one(
            {"titre": "Le Masque", "date": datetime(2012, 3, 25)}
        ).inserted_id
    )
    livre = str(
        db.livres.insert_one(
            {"titre": "Electrochocs", "episodes": [episode]}
        ).inserted_id
    )
    db.livresauteurs_cache.insert_one(
        {"episode_oid": episode, "book_id": ObjectId(livre), "titre": "Electrochoc"}
    )
    db.avis_critiques.insert_one(
        {"episode_oid": episode, "summary": TEMOIN["resume"], "livres_ecartes": []}
    )
    whisper = {
        "transcription": [
            {"offsets": {"from": debut, "to": fin}, "text": texte}
            for debut, fin, texte in TEMOIN["segments"]
        ]
    }

    passages_service.enregistrer_segments(episode, whisper)

    etat = lire(client, episode)
    du_livre = [p for p in etat["passages"] if p["livre_id"] == livre]
    ids = {p["id"] for p in du_livre}
    assert len(du_livre) == 2
    assert {p["critique"] for p in du_livre} == {
        "Olivia de Lamberterie",
        "Michel Crépu",
    }
    assert all(p["partage_avec"] not in ids for p in du_livre)
    stockes = list(db.passages.find({"episode_oid": episode}))
    assert not [p for p in stockes if p.get("partage_avec") == p["titre"]]


def test_lier_renvoie_au_passage_de_la_bonne_citation(
    client: TestClient, db: Any, emission: dict[str, str]
) -> None:
    """Les deux citations du livre portent exactement le même titre : le lien
    d'un voisin doit viser celle qui le suit, pas la première du même titre."""
    episode, livre = emission["episode"], emission["livre"]
    db.avis_critiques.update_one(
        {"episode_oid": episode},
        {
            "$set": {
                "summary": TEMOIN["resume"].replace(
                    "| Electrochoc |", "| Electrochocs |"
                )
            }
        },
    )
    db.passages.update_many({}, {"$set": {"fige": False}})
    michel = db.passages.insert_one(
        {
            "episode_oid": episode,
            "titre": "Electrochocs",
            "critique": "Michel Crépu",
            "livre_oid": livre,
            "debut_ms": CONDOTTIERE[1],
            "fin_ms": 3_241_160,
            "origine": "corrige",
            "supprime": False,
            "updated_at": datetime.now(UTC),
        }
    ).inserted_id
    condottiere = db.passages.find_one({"titre": "Le condottière"})["_id"]

    reponse = client.post(f"/api/passages/{condottiere}/lier")

    assert reponse.status_code == 200, reponse.text
    lie = next(p for p in reponse.json()["passages"] if p["id"] == str(condottiere))
    assert lie["partage_avec"] == str(michel)
    assert (lie["debut_ms"], lie["fin_ms"]) == (CONDOTTIERE[0], 3_241_160)
