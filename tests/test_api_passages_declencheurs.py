"""Ce qui relance le repérage des Passages d'un épisode (Issue #427, tranche 2b).

Le repérage est recalculé quand le résumé est enregistré, qu'un titre est
écarté ou rétabli, ou qu'un livre est validé (Issue #499). Les Passages
corrigés, figés ou supprimés ne sont jamais refaits par un recalcul.

Les routes tournent sur une base mongomock branchée sur le vrai
`mongodb_service` (vrais filtres, vrais types), avec le témoin du 15/11/2026.
"""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from unittest.mock import patch

import mongomock
import pytest
from bson import ObjectId
from fastapi.testclient import TestClient

from tests.fixtures.passages_livres import tout_figer, traiter_les_livres


FIXTURE = Path(__file__).parent / "fixtures" / "passages" / "temoin_2026-11-15.json"
TEMOIN = json.loads(FIXTURE.read_text())
# id du livre « Vivre après » (livres._id), une String dans passages.livre_oid
LIVRE_VIVRE_APRES = "6afd594de81df360960133fc"  # pragma: allowlist secret


def sortie_whisper() -> dict[str, Any]:
    return {
        "transcription": [
            {"offsets": {"from": debut, "to": fin}, "text": texte}
            for debut, fin, texte in TEMOIN["segments"]
        ]
    }


@pytest.fixture
def db() -> Iterator[Any]:
    """Le vrai mongodb_service, branché sur une base mongomock."""
    from back_office_lmelp.services.mongodb_service import mongodb_service

    base: Any = mongomock.MongoClient().db
    collections: dict[str, Any] = {
        "db": base,
        "episodes_collection": base.episodes,
        "avis_critiques_collection": base.avis_critiques,
        "emissions_collection": base.emissions,
        "livresauteurs_cache_collection": base.livresauteurs_cache,
        "auteurs_collection": base.auteurs,
        "livres_collection": base.livres,
        "editeurs_collection": base.editeurs,
    }
    with patch.multiple(mongodb_service, **collections):
        yield base


@pytest.fixture
def client(db: Any) -> TestClient:
    from back_office_lmelp.app import app

    return TestClient(app)


@pytest.fixture
def episode(db: Any) -> str:
    """Épisode du 15/11/2026, son résumé, son émission et ses Passages repérés."""
    from back_office_lmelp.services.passages_service import passages_service

    episode_id = db.episodes.insert_one(
        {"titre": "Le Masque du 15/11/2026"}
    ).inserted_id
    oid = str(episode_id)
    avis_id = db.avis_critiques.insert_one(
        {"episode_oid": oid, "summary": TEMOIN["resume"]}
    ).inserted_id
    db.emissions.insert_one({"episode_id": episode_id, "avis_critique_id": avis_id})
    passages_service.enregistrer_segments(oid, sortie_whisper())
    return oid


def titres_des_passages(client: TestClient, episode: str) -> list[str]:
    data = client.get(f"/api/episodes/{episode}/passages").json()
    return [p["titre"] for p in data["passages"]]


def test_ecarter_un_titre_retire_son_passage(client, episode):
    assert "Vivre après" in titres_des_passages(client, episode)

    response = client.post(
        "/api/livres-auteurs/ecarter",
        json={
            "episode_oid": episode,
            "titre": "Vivre après",
            "auteur": "Jérôme Garcin",
        },
    )

    assert response.status_code == 200
    data = client.get(f"/api/episodes/{episode}/passages").json()
    assert "Vivre après" not in [p["titre"] for p in data["passages"]]
    assert "Vivre après" not in [s["titre"] for s in data["sans_passage"]]


def test_retablir_un_titre_ecarte_lui_rend_son_passage(client, db, episode):
    emission = db.emissions.find_one({"episode_id": ObjectId(episode)})
    client.post(
        f"/api/emissions/{emission['_id']}/livres-ecartes",
        json={"titre": "Vivre après", "auteur": "Jérôme Garcin"},
    )

    response = client.delete(
        f"/api/emissions/{emission['_id']}/livres-ecartes",
        params={"titre": "Vivre après"},
    )

    assert response.status_code == 200
    assert "Vivre après" in titres_des_passages(client, episode)


def test_un_nouveau_resume_relance_le_reperage(client, episode):
    sans_vivre_apres = "\n".join(
        ligne for ligne in TEMOIN["resume"].splitlines() if "Vivre après" not in ligne
    )

    response = client.post(
        "/api/avis-critiques/save",
        json={
            "episode_id": episode,
            "summary": sans_vivre_apres,
            "summary_phase1": sans_vivre_apres,
            "metadata": {},
        },
    )

    assert response.status_code == 200
    titres = titres_des_passages(client, episode)
    assert "Vivre après" not in titres
    assert len(titres) == 8


def passages_et_sans_passage(client: TestClient, episode: str) -> dict[str, Any]:
    return dict(client.get(f"/api/episodes/{episode}/passages").json())


def valider(
    db: Any, episode: str, titre: str, titre_valide: str, livre_oid: str
) -> None:
    """Ce que fait une validation : le cache reçoit le livre et le titre validé,
    puis le résumé est réécrit avec le titre validé. Aucun déclencheur."""
    db.livresauteurs_cache.insert_one(
        {
            "episode_oid": episode,
            "titre": titre,
            "validated_title": titre_valide,
            "status": "mongo",
            "book_id": ObjectId(livre_oid),
        }
    )
    avis = db.avis_critiques.find_one({"episode_oid": episode})
    db.avis_critiques.update_one(
        {"_id": avis["_id"]},
        {"$set": {"summary": avis["summary"].replace(titre, titre_valide)}},
    )


def valider_par_la_route(
    client: TestClient, db: Any, episode: str, titre: str, auteur: str
) -> dict[str, Any]:
    """Valide un livre du résumé comme la page Livres et Auteurs."""
    avis = db.avis_critiques.find_one({"episode_oid": episode})
    response = client.post(
        "/api/livres-auteurs/validate-suggestion",
        json={
            "episode_oid": episode,
            "avis_critique_id": str(avis["_id"]),
            "auteur": auteur,
            "titre": titre,
            "user_validated_author": auteur,
            "user_validated_title": titre,
        },
    )
    assert response.status_code == 200, response.text
    return dict(response.json())


def passage_de(db: Any, episode: str, titre: str) -> dict[str, Any]:
    return dict(db.passages.find_one({"episode_oid": episode, "titre": titre}))


def test_valider_un_livre_relance_le_reperage(client, db, episode):
    """Le Passage repéré est refait : il porte en base le livre validé, ce que
    lit l'export de lmelp-mobile."""
    assert livre_oid_en_base(db, episode, "Vivre après") is None

    resultat = valider_par_la_route(client, db, episode, "Vivre après", "Jérôme Garcin")

    assert livre_oid_en_base(db, episode, "Vivre après") == resultat["book_id"]
    assert passage_de(db, episode, "Vivre après")["origine"] == "auto"


def test_valider_un_livre_ne_deplace_pas_un_passage_corrige(client, db, episode):
    db.passages.update_one(
        {"episode_oid": episode, "titre": "Vivre après"},
        {"$set": {"debut_ms": 2_500_000, "origine": "corrige"}},
    )

    resultat = valider_par_la_route(client, db, episode, "Vivre après", "Jérôme Garcin")

    vivre_apres = [
        p
        for p in passages_et_sans_passage(client, episode)["passages"]
        if p["livre_id"] == resultat["book_id"]
    ]
    assert len(vivre_apres) == 1
    assert vivre_apres[0]["debut_ms"] == 2_500_000
    assert vivre_apres[0]["origine"] == "corrige"


def test_valider_un_livre_ne_refait_pas_un_passage_fige(client, db, episode):
    valider_par_la_route(client, db, episode, "Vivre après", "Jérôme Garcin")
    fige = passage_de(db, episode, "Vivre après")
    assert client.post(f"/api/passages/{fige['_id']}/figer").status_code == 200

    valider_par_la_route(client, db, episode, "Rouge Truite", "Pierric Bailly")

    apres = passage_de(db, episode, "Vivre après")
    assert db.passages.count_documents({"episode_oid": episode, "fige": True}) == 1
    assert titres_des_passages(client, episode).count("Vivre après") == 1
    assert apres["_id"] == fige["_id"]
    assert apres["fige"] is True
    assert (apres["debut_ms"], apres["fin_ms"]) == (fige["debut_ms"], fige["fin_ms"])


def test_valider_un_livre_ne_recree_pas_un_passage_supprime(client, db, episode):
    passage = passage_de(db, episode, "Vivre après")
    assert client.post(f"/api/passages/{passage['_id']}/supprimer").status_code == 200

    valider_par_la_route(client, db, episode, "Vivre après", "Jérôme Garcin")

    assert "Vivre après" not in titres_des_passages(client, episode)
    assert (
        db.passages.count_documents({"episode_oid": episode, "titre": "Vivre après"})
        == 1
    )


def test_un_echec_du_reperage_ne_fait_pas_echouer_la_validation(
    client, db, episode, caplog
):
    from back_office_lmelp.services.passages_service import passages_service

    with patch.object(
        passages_service, "recalculer", side_effect=RuntimeError("segments illisibles")
    ):
        resultat = valider_par_la_route(
            client, db, episode, "Vivre après", "Jérôme Garcin"
        )

    assert resultat["success"] is True
    assert f"Passages non recalculés pour {episode}" in caplog.text
    assert "segments illisibles" in caplog.text


def test_un_nouveau_resume_detache_les_livres_jusqu_a_leur_revalidation(
    client, db, episode
):
    """Le livre est détaché de l'épisode à la sauvegarde (Issue #508) : le
    Passage n'a plus son lien jusqu'à la revalidation du livre, qui le rend."""
    db.livres.insert_one(
        {
            "_id": ObjectId(LIVRE_VIVRE_APRES),
            "titre": "Vivre après",
            "episodes": [episode],
        }
    )

    client.post(
        "/api/avis-critiques/save",
        json={
            "episode_id": episode,
            "summary": TEMOIN["resume"],
            "summary_phase1": TEMOIN["resume"],
            "metadata": {},
        },
    )

    passages = {
        p["titre"]: p for p in passages_et_sans_passage(client, episode)["passages"]
    }
    assert passages["Vivre après"]["livre_id"] != LIVRE_VIVRE_APRES
    assert db.livres.find_one({"_id": ObjectId(LIVRE_VIVRE_APRES)})["episodes"] == []


def test_un_passage_corrige_d_un_titre_ecarte_est_masque_puis_revient(
    client, db, episode
):
    db.passages.update_one(
        {"episode_oid": episode, "titre": "Vivre après"},
        {"$set": {"debut_ms": 2_500_000, "origine": "corrige"}},
    )
    emission = db.emissions.find_one({"episode_id": ObjectId(episode)})
    route = f"/api/emissions/{emission['_id']}/livres-ecartes"

    client.post(route, json={"titre": "Vivre après", "auteur": "Jérôme Garcin"})
    assert "Vivre après" not in titres_des_passages(client, episode)

    client.delete(route, params={"titre": "Vivre après"})
    passages = {
        p["titre"]: p for p in passages_et_sans_passage(client, episode)["passages"]
    }
    assert passages["Vivre après"]["debut_ms"] == 2_500_000


def livre_oid_en_base(db: Any, episode: str, titre: str) -> Any:
    """Ce que lit l'export de lmelp-mobile : le champ stocké, pas la lecture."""
    return db.passages.find_one({"episode_oid": episode, "titre": titre})["livre_oid"]


def test_figer_un_passage_pose_son_livre_oid_en_base(client, db, episode):
    """Issue #479 : un Passage figé sans `livre_oid` est écarté de l'export."""
    valider(db, episode, "Vivre après", "Vivre après (récit)", LIVRE_VIVRE_APRES)
    assert livre_oid_en_base(db, episode, "Vivre après") is None
    passage = next(
        p
        for p in passages_et_sans_passage(client, episode)["passages"]
        if p["livre_id"] == LIVRE_VIVRE_APRES
    )

    response = client.post(f"/api/passages/{passage['id']}/figer")

    assert response.status_code == 200
    assert livre_oid_en_base(db, episode, "Vivre après") == LIVRE_VIVRE_APRES


def test_valider_l_emission_pose_le_livre_oid_des_passages(client, db, episode):
    valider(db, episode, "Vivre après", "Vivre après (récit)", LIVRE_VIVRE_APRES)
    traiter_les_livres(db, episode, TEMOIN["resume"])
    tout_figer(client, episode)

    response = client.post(f"/api/episodes/{episode}/passages/validation")

    assert response.status_code == 200
    assert livre_oid_en_base(db, episode, "Vivre après") == LIVRE_VIVRE_APRES


def test_le_rattrapage_pose_le_livre_oid_de_toutes_les_emissions(client, db, episode):
    valider(db, episode, "Vivre après", "Vivre après (récit)", LIVRE_VIVRE_APRES)

    response = client.post("/api/passages/rattraper-livres")

    assert response.status_code == 200
    assert response.json()["mis_a_jour"] >= 1
    assert livre_oid_en_base(db, episode, "Vivre après") == LIVRE_VIVRE_APRES
    assert client.post("/api/passages/rattraper-livres").json() == {"mis_a_jour": 0}
