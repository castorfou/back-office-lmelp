"""Relancer le repérage des Passages d'une émission (Issue #506).

Un Passage supprimé ou remis à placer protège sa citation contre le repérage.
Rejouer l'auto-repérage lève ces protections ; les Passages corrigés et figés
ne bougent pas. Routes réelles sur mongomock, témoin du
15/11/2026.
"""

# les fixtures importées sont redéclarées en paramètres
# ruff: noqa: F811

from datetime import datetime
from typing import Any

from bson import ObjectId

from tests.test_api_passages_correction import (  # noqa: F401
    client,
    db,
    episode,
    episode_traite,
    lire,
    passage,
    phrase_apres,
)


def rejouer(client: Any, episode: str) -> Any:
    return client.post(f"/api/episodes/{episode}/passages/rejouer")


def bornes(p: dict[str, Any]) -> tuple[int, int]:
    return p["debut_ms"], p["fin_ms"]


def valider(db: Any, episode: str) -> None:
    db.episodes.update_one(
        {"_id": ObjectId(episode)},
        {"$set": {"passages_valides_le": datetime(2026, 11, 20)}},
    )


def test_rejouer_repere_de_nouveau_un_passage_supprime(client, db, episode):
    avant = passage(client, episode, "Vivre après")
    # des bornes fausses, tirées d'anciens Segments
    db.passages.update_one(
        {"titre": "Vivre après"}, {"$set": {"debut_ms": 27_000, "fin_ms": 64_000}}
    )
    client.post(f"/api/passages/{avant['id']}/supprimer")

    response = rejouer(client, episode)

    assert response.status_code == 200
    assert response.json()["supprimes"] == []
    apres = passage(client, episode, "Vivre après")
    assert bornes(apres) == bornes(avant)
    assert apres["origine"] == "auto"


def test_un_livre_remis_a_placer_est_signale_puis_repere_de_nouveau(client, episode):
    avant = passage(client, episode, "Vivre après")
    retire = client.post(f"/api/passages/{avant['id']}/remettre").json()
    a_placer = {s["titre"]: s["a_placer"] for s in retire["sans_passage"]}
    assert a_placer["Vivre après"] is True

    rejouer(client, episode)

    assert bornes(passage(client, episode, "Vivre après")) == bornes(avant)


def test_rejouer_garde_les_passages_corriges_et_figes(client, episode_traite):
    episode = episode_traite
    fondateur = passage(client, episode, "Le Fondateur")
    client.patch(
        f"/api/passages/{fondateur['id']}/debut",
        json={"debut_ms": phrase_apres(fondateur["debut_ms"])},
    )
    vivre = passage(client, episode, "Vivre après")
    assert client.post(f"/api/passages/{vivre['id']}/figer").status_code == 200
    corrige = passage(client, episode, "Le Fondateur")

    rejouer(client, episode)

    apres = passage(client, episode, "Le Fondateur")
    assert bornes(apres) == bornes(corrige)
    assert apres["origine"] == "corrige"
    assert passage(client, episode, "Vivre après")["id"] == vivre["id"]


def test_la_validation_de_l_emission_est_retiree(client, db, episode):
    valider(db, episode)

    response = rejouer(client, episode)

    assert response.json()["valide"] is False


def test_sans_segments_rien_n_est_supprime(client, db, episode):
    vivre = passage(client, episode, "Vivre après")
    client.post(f"/api/passages/{vivre['id']}/supprimer")
    db.episode_segments.delete_many({})
    valider(db, episode)
    avant = list(db.passages.find())

    response = rejouer(client, episode)

    assert response.status_code == 422
    assert list(db.passages.find()) == avant
    assert "passages_valides_le" in db.episodes.find_one({"_id": ObjectId(episode)})


def test_une_emission_inconnue_repond_404(client):
    response = rejouer(client, "6af98629a3c9beafb9dcb702")

    assert response.status_code == 404
