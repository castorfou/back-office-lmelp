"""Régénérer un résumé détache les livres de l'émission (Issue #508).

La sauvegarde d'un nouveau résumé retire l'épisode de ses livres et les note
sur l'avis (`livres_detaches`) sans rien supprimer ; la purge des livres que le
nouveau résumé ne cite plus attend la fin de la validation.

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

from tests.fixtures.passages_livres import traiter_les_livres


FIXTURE = Path(__file__).parent / "fixtures" / "passages" / "temoin_2026-11-15.json"
TEMOIN = json.loads(FIXTURE.read_text())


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
    """Épisode du 15/11/2026 : son résumé, son émission et ses livres en base."""
    episode_id = db.episodes.insert_one(
        {"titre": "Le Masque du 15/11/2026"}
    ).inserted_id
    oid = str(episode_id)
    avis_id = db.avis_critiques.insert_one(
        {"episode_oid": oid, "summary": TEMOIN["resume"]}
    ).inserted_id
    db.emissions.insert_one({"episode_id": episode_id, "avis_critique_id": avis_id})
    traiter_les_livres(db, oid, TEMOIN["resume"])
    return oid


def sauvegarder(client: TestClient, episode: str, resume: str) -> Any:
    return client.post(
        "/api/avis-critiques/save",
        json={
            "episode_id": episode,
            "summary": resume,
            "summary_phase1": resume,
            "metadata": {},
        },
    )


def sans_la_ligne(resume: str, titre: str) -> str:
    return "\n".join(ligne for ligne in resume.splitlines() if titre not in ligne)


def test_un_nouveau_resume_detache_les_livres_de_l_episode_sans_rien_supprimer(
    client, db, episode
):
    livres_avant = {livre["_id"] for livre in db.livres.find()}
    assert livres_avant
    assert all(episode in livre["episodes"] for livre in db.livres.find())

    response = sauvegarder(
        client, episode, sans_la_ligne(TEMOIN["resume"], "Vivre après")
    )

    assert response.status_code == 200, response.text
    assert {livre["_id"] for livre in db.livres.find()} == livres_avant
    assert all(episode not in livre["episodes"] for livre in db.livres.find())
    avis = db.avis_critiques.find_one({"episode_oid": episode})
    assert set(avis["livres_detaches"]) == livres_avant
    assert all(isinstance(oid, ObjectId) for oid in avis["livres_detaches"])


def test_la_sauvegarde_liste_les_livres_que_le_nouveau_resume_ne_cite_plus(
    client, episode
):
    response = sauvegarder(
        client, episode, sans_la_ligne(TEMOIN["resume"], "Vivre après")
    )

    assert response.status_code == 200, response.text
    assert response.json()["livres_non_cites"] == [
        {"titre": "Vivre après", "auteur": "Jérôme Garcin"}
    ]


def test_un_resume_identique_ne_signale_aucun_livre_perdu(client, episode):
    response = sauvegarder(client, episode, TEMOIN["resume"])

    assert response.json()["livres_non_cites"] == []


def ajouter_livre(db: Any, episode: str, titre: str, auteur: str) -> dict[str, Any]:
    """Un livre en base avec son auteur, ses Passages et un signalement."""
    auteur_id = db.auteurs.insert_one({"nom": auteur}).inserted_id
    livre_id = db.livres.insert_one(
        {"titre": titre, "auteur_id": auteur_id, "episodes": [episode]}
    ).inserted_id
    db.auteurs.update_one({"_id": auteur_id}, {"$set": {"livres": [str(livre_id)]}})
    db.passages.insert_one(
        {
            "episode_oid": episode,
            "titre": titre,
            "livre_oid": str(livre_id),
            "debut_ms": 1_000,
            "fin_ms": 5_000,
            "origine": "corrige",
            "supprime": False,
        }
    )
    db.signalements.insert_one(
        {
            "episode_oid": episode,
            "livre_oid": str(livre_id),
            "debut_ms": 1_000,
            "fin_ms": 5_000,
            "motif": "debut",
            "etat": "ouvert",
        }
    )
    return {"livre_id": livre_id, "auteur_id": auteur_id}


def detacher(db: Any, episode: str, *livre_ids: ObjectId) -> None:
    """L'état laissé par la sauvegarde d'un nouveau résumé."""
    db.livres.update_many(
        {"_id": {"$in": list(livre_ids)}}, {"$pull": {"episodes": episode}}
    )
    db.avis_critiques.update_one(
        {"episode_oid": episode}, {"$set": {"livres_detaches": list(livre_ids)}}
    )


def test_la_purge_supprime_le_livre_detache_ses_passages_signalements_et_auteur(
    db, episode
):
    from back_office_lmelp.services.mongodb_service import mongodb_service

    montaigne = ajouter_livre(
        db, episode, "Journal de voyage en Italie", "Michel de Montaigne"
    )
    detacher(db, episode, montaigne["livre_id"])

    mongodb_service.purger_livres_detaches(episode)

    assert db.livres.find_one({"_id": montaigne["livre_id"]}) is None
    assert db.auteurs.find_one({"_id": montaigne["auteur_id"]}) is None
    assert db.passages.count_documents({"livre_oid": str(montaigne["livre_id"])}) == 0
    assert (
        db.signalements.count_documents({"livre_oid": str(montaigne["livre_id"])}) == 0
    )
    avis = db.avis_critiques.find_one({"episode_oid": episode})
    assert avis["livres_detaches"] == []


def test_un_livre_detache_mais_cite_ailleurs_est_seulement_delie(db, episode):
    from back_office_lmelp.services.mongodb_service import mongodb_service

    autre_episode = str(ObjectId())
    livre = ajouter_livre(db, episode, "Rouge Truite", "Pierric Bailly")
    db.livres.update_one(
        {"_id": livre["livre_id"]}, {"$push": {"episodes": autre_episode}}
    )
    db.passages.insert_one(
        {
            "episode_oid": autre_episode,
            "titre": "Rouge Truite",
            "livre_oid": str(livre["livre_id"]),
            "origine": "auto",
        }
    )
    detacher(db, episode, livre["livre_id"])

    mongodb_service.purger_livres_detaches(episode)

    survivant = db.livres.find_one({"_id": livre["livre_id"]})
    assert survivant["episodes"] == [autre_episode]
    assert db.auteurs.find_one({"_id": livre["auteur_id"]}) is not None
    # les Passages de l'émission disparaissent, ceux de l'autre émission restent
    assert db.passages.count_documents({"episode_oid": episode}) == 0
    assert db.passages.count_documents({"episode_oid": autre_episode}) == 1
    assert db.signalements.count_documents({"episode_oid": episode}) == 0


def test_un_auteur_qui_a_d_autres_livres_n_est_pas_supprime(db, episode):
    from back_office_lmelp.services.mongodb_service import mongodb_service

    livre = ajouter_livre(db, episode, "Rouge Truite", "Pierric Bailly")
    autre_livre = db.livres.insert_one(
        {"titre": "Le Pays des hommes", "auteur_id": livre["auteur_id"], "episodes": []}
    ).inserted_id
    db.auteurs.update_one(
        {"_id": livre["auteur_id"]},
        {"$set": {"livres": [str(livre["livre_id"]), str(autre_livre)]}},
    )
    detacher(db, episode, livre["livre_id"])

    mongodb_service.purger_livres_detaches(episode)

    assert db.livres.find_one({"_id": livre["livre_id"]}) is None
    auteur = db.auteurs.find_one({"_id": livre["auteur_id"]})
    assert auteur["livres"] == [str(autre_livre)]


def test_un_livre_detache_puis_revalide_garde_son_id_et_ses_passages(db, episode):
    from back_office_lmelp.services.mongodb_service import mongodb_service

    livre = ajouter_livre(db, episode, "Rouge Truite", "Pierric Bailly")
    detacher(db, episode, livre["livre_id"])
    # la revalidation le rattache au même document
    db.livres.update_one({"_id": livre["livre_id"]}, {"$push": {"episodes": episode}})

    mongodb_service.purger_livres_detaches(episode)

    assert db.livres.find_one({"_id": livre["livre_id"]}) is not None
    assert db.passages.count_documents({"livre_oid": str(livre["livre_id"])}) == 1
    avis = db.avis_critiques.find_one({"episode_oid": episode})
    assert avis["livres_detaches"] == []


def valider_ligne(client: TestClient, db: Any, episode: str, ligne: Any) -> None:
    """Valide un livre du résumé comme la page Livres et Auteurs."""
    avis = db.avis_critiques.find_one({"episode_oid": episode})
    response = client.post(
        "/api/livres-auteurs/validate-suggestion",
        json={
            "episode_oid": episode,
            "avis_critique_id": str(avis["_id"]),
            "auteur": ligne.auteur,
            "titre": ligne.titre,
            "user_validated_author": ligne.auteur,
            "user_validated_title": ligne.titre,
        },
    )
    assert response.status_code == 200, response.text


def test_la_purge_attend_la_validation_du_dernier_livre_de_l_emission(
    client, db, episode
):
    from back_office_lmelp.utils.reperage_passages import livres_du_resume

    nouveau_resume = sans_la_ligne(TEMOIN["resume"], "Vivre après")
    vivre_apres = db.livres.find_one({"titre": "Vivre après"})
    db.passages.insert_one(
        {
            "episode_oid": episode,
            "titre": "Vivre après",
            "livre_oid": str(vivre_apres["_id"]),
            "origine": "corrige",
            "supprime": False,
        }
    )
    sauvegarder(client, episode, nouveau_resume)
    lignes = list(
        {ligne.titre: ligne for ligne in livres_du_resume(nouveau_resume)}.values()
    )

    for ligne in lignes[:-1]:
        valider_ligne(client, db, episode, ligne)
        assert db.livres.find_one({"_id": vivre_apres["_id"]}) is not None

    valider_ligne(client, db, episode, lignes[-1])

    assert db.livres.find_one({"_id": vivre_apres["_id"]}) is None
    assert db.passages.count_documents({"livre_oid": str(vivre_apres["_id"])}) == 0
    assert db.auteurs.find_one({"nom": "Jérôme Garcin"}) is None
    # les livres revalidés gardent leur document
    assert db.livres.count_documents({"episodes": episode}) == len(lignes)


def test_la_purge_a_lieu_aussi_quand_babelio_verifie_tous_les_livres(
    client, db, episode
):
    from back_office_lmelp.utils.reperage_passages import livres_du_resume

    nouveau_resume = sans_la_ligne(TEMOIN["resume"], "Vivre après")
    vivre_apres = db.livres.find_one({"titre": "Vivre après"})
    sauvegarder(client, episode, nouveau_resume)
    avis = db.avis_critiques.find_one({"episode_oid": episode})
    lignes = list(
        {ligne.titre: ligne for ligne in livres_du_resume(nouveau_resume)}.values()
    )

    response = client.post(
        "/api/set-validation-results",
        json={
            "episode_oid": episode,
            "avis_critique_id": str(avis["_id"]),
            "books": [
                {
                    "auteur": ligne.auteur,
                    "titre": ligne.titre,
                    "editeur": ligne.editeur,
                    "programme": True,
                    "validation_status": "verified",
                }
                for ligne in lignes
            ],
        },
    )

    assert response.status_code == 200, response.text
    assert db.livres.find_one({"_id": vivre_apres["_id"]}) is None
