"""Passages de plusieurs livres en un appel (Issue #464).

Palmarès, OnKindle, Mes recommandations et la page Auteur affichent des dizaines
de livres sans contexte d'émission : un appel par livre serait trop coûteux.
`POST /api/livres/passages-resume` rend, pour une liste de livres, tous leurs
Passages par date (liste vide si aucun). Routes réelles, vrai `mongodb_service`
sur mongomock.
"""

import json
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from typing import Any
from unittest.mock import patch

import mongomock
import pytest
from bson import ObjectId
from fastapi.testclient import TestClient


FIXTURE = Path(__file__).parent / "fixtures" / "passages" / "temoin_2026-11-15.json"
TEMOIN = json.loads(FIXTURE.read_text())
URL = "/api/livres/passages-resume"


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


def creer_emission(db: Any, jour: int, avec_segments: bool = True) -> str:
    """Une émission de novembre 2026, son résumé et ses Passages repérés."""
    from back_office_lmelp.services.passages_service import passages_service

    oid = str(
        db.episodes.insert_one(
            {"titre": f"Le Masque du {jour}/11/2026", "date": datetime(2026, 11, jour)}
        ).inserted_id
    )
    db.avis_critiques.insert_one({"episode_oid": oid, "summary": TEMOIN["resume"]})
    if avec_segments:
        passages_service.enregistrer_segments(
            oid,
            {
                "transcription": [
                    {"offsets": {"from": debut, "to": fin}, "text": texte}
                    for debut, fin, texte in TEMOIN["segments"]
                ]
            },
        )
    return oid


def test_chaque_livre_recoit_ses_passages_ou_une_liste_vide(client, db):
    emission = creer_emission(db, 15)
    avec = db.livres.insert_one({"titre": "Le Fondateur", "episodes": [emission]})
    sans = db.livres.insert_one({"titre": "Hors émission", "episodes": []})

    response = client.post(
        URL, json={"livre_ids": [str(avec.inserted_id), str(sans.inserted_id)]}
    )

    assert response.status_code == 200
    data = response.json()
    assert set(data) == {str(avec.inserted_id), str(sans.inserted_id)}
    (passage,) = data[str(avec.inserted_id)]
    assert passage["livre_id"] == str(avec.inserted_id)
    assert passage["episode_id"] == emission
    assert passage["date"] == "2026-11-15"
    assert "verifie" in passage
    assert data[str(sans.inserted_id)] == []


def test_un_livre_presente_dans_deux_emissions_a_ses_passages_par_date(client, db):
    recente = creer_emission(db, 22)
    ancienne = creer_emission(db, 15)
    livre = db.livres.insert_one(
        {"titre": "Le Fondateur", "episodes": [recente, ancienne]}
    )

    data = client.post(URL, json={"livre_ids": [str(livre.inserted_id)]}).json()

    passages = data[str(livre.inserted_id)]
    assert [p["date"] for p in passages] == ["2026-11-15", "2026-11-22"]
    assert [p["episode_id"] for p in passages] == [ancienne, recente]


def test_une_emission_n_est_lue_qu_une_fois_pour_plusieurs_livres(client, db):
    from back_office_lmelp.services.passages_service import passages_service

    emission = creer_emission(db, 15)
    a = db.livres.insert_one({"titre": "Le Fondateur", "episodes": [emission]})
    b = db.livres.insert_one({"titre": "Vivre après", "episodes": [emission]})

    with patch.object(
        passages_service, "passages_de", wraps=passages_service.passages_de
    ) as lecture:
        data = client.post(
            URL, json={"livre_ids": [str(a.inserted_id), str(b.inserted_id)]}
        ).json()

    assert lecture.call_count == 1
    assert len(data[str(a.inserted_id)]) == 1
    assert len(data[str(b.inserted_id)]) == 1


def test_un_id_invalide_est_ignore(client, db):
    assert client.post(URL, json={"livre_ids": ["pas-un-id"]}).json() == {}


def test_une_liste_trop_longue_est_refusee(client):
    ids = [str(ObjectId()) for _ in range(1001)]

    assert client.post(URL, json={"livre_ids": ids}).status_code == 422


def test_un_corps_absent_est_refuse(client):
    assert client.post(URL).status_code == 422


def test_les_livres_sont_cherches_par_objectid(client, db):
    """`livres._id` est un ObjectId : les ids reçus (chaînes) sont convertis."""
    from back_office_lmelp.services.mongodb_service import mongodb_service

    livre = db.livres.insert_one({"titre": "Le Fondateur", "episodes": []})
    vue = mongodb_service.get_collection("livres")

    with patch.object(
        type(vue), "find", autospec=True, side_effect=type(vue).find
    ) as find:
        client.post(URL, json={"livre_ids": [str(livre.inserted_id)]})

    filtre = find.call_args.args[1]
    assert filtre == {"_id": {"$in": [livre.inserted_id]}}
    assert all(isinstance(i, ObjectId) for i in filtre["_id"]["$in"])
