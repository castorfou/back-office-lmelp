"""Passage partagé : deux livres présentés d'un seul tenant (Issue #435).

Un critique présente parfois plusieurs livres d'un seul tenant : le même
extrait vaut pour chacun. Le livre qui renvoie au Passage d'un voisin (le
suiveur) garde son document, avec `partage_avec` (titre du résumé du livre de
référence) et une copie des bornes de la référence : les lecteurs (fiches,
export lmelp-mobile) n'y voient qu'un Passage ordinaire. Routes réelles, vrai
`mongodb_service` sur mongomock.
"""

import json
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from typing import Any
from unittest.mock import patch

import mongomock
import pytest
from fastapi.testclient import TestClient

from tests.fixtures.passages_livres import traiter_les_livres


FIXTURES = Path(__file__).parent / "fixtures" / "passages"
# Michel Crépu présente « Le parapluie de Simon Leys » et « Quand vous viendrez
# me voir aux antipodes » d'un seul tenant, après l'appel « Michel. » (0,54 s)
CREPU = json.loads((FIXTURES / "temoin_2015-06-28.json").read_text())
PARAPLUIE = "Le parapluie de Simon Leys"
ANTIPODES = "Quand vous viendrez me voir aux antipodes"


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


def creer_episode(db: Any, temoin: dict[str, Any]) -> str:
    from back_office_lmelp.services.passages_service import passages_service

    oid = str(
        db.episodes.insert_one(
            {"titre": "Le Masque", "date": datetime(2015, 6, 28)}
        ).inserted_id
    )
    db.avis_critiques.insert_one(
        {
            "episode_oid": oid,
            "summary": temoin["resume"],
            "livres_ecartes": temoin.get("livres_ecartes") or [],
        }
    )
    whisper = {
        "transcription": [
            {"offsets": {"from": debut, "to": fin}, "text": texte}
            for debut, fin, texte in temoin["segments"]
        ]
    }
    passages_service.enregistrer_segments(oid, whisper)
    return oid


@pytest.fixture
def crepu(db: Any) -> str:
    return creer_episode(db, CREPU)


def lire(client: TestClient, episode: str) -> dict[str, Any]:
    return dict(client.get(f"/api/episodes/{episode}/passages?segments=false").json())


def passage(client: TestClient, episode: str, titre: str) -> dict[str, Any]:
    return next(p for p in lire(client, episode)["passages"] if p["titre"] == titre)


def test_un_livre_reduit_a_l_appel_du_critique_partage_le_passage_du_suivant(
    client, db, crepu
):
    parapluie = passage(client, crepu, PARAPLUIE)
    antipodes = passage(client, crepu, ANTIPODES)

    # le Parapluie s'écoute exactement comme les Antipodes
    assert (parapluie["debut_ms"], parapluie["fin_ms"]) == (
        antipodes["debut_ms"],
        antipodes["fin_ms"],
    )
    assert antipodes["fin_ms"] - antipodes["debut_ms"] > 30_000
    assert parapluie["partage_avec"] == antipodes["id"]
    assert antipodes["partage_avec"] is None
    # l'export lmelp-mobile lit les bornes dans le document : elles y sont
    stocke = db.passages.find_one({"titre": PARAPLUIE})
    assert stocke["partage_avec"] == ANTIPODES
    assert (stocke["debut_ms"], stocke["fin_ms"]) == (
        antipodes["debut_ms"],
        antipodes["fin_ms"],
    )


def test_des_livres_presentes_en_rafale_renvoient_tous_au_meme_passage():
    from back_office_lmelp.services.passages_service import _partager_les_appels

    def auto(titre: str, debut: int, fin: int) -> dict[str, Any]:
        return {"titre": titre, "debut_ms": debut, "fin_ms": fin, "origine": "auto"}

    # trois Grossman d'un même critique : deux appels courts, puis le débat
    premier, second = auto("Grossman 1", 1_000, 1_500), auto("Grossman 2", 1_500, 2_200)
    troisieme = auto("Grossman 3", 2_200, 90_000)

    _partager_les_appels([premier, second, troisieme], [])

    assert premier["partage_avec"] == second["partage_avec"] == "Grossman 3"
    assert "partage_avec" not in troisieme
    # l'appel du premier livre ouvre le Passage partagé
    for livre in (premier, second, troisieme):
        assert (livre["debut_ms"], livre["fin_ms"]) == (1_000, 90_000)


def test_un_passage_court_qui_ne_touche_pas_le_suivant_reste_seul():
    from back_office_lmelp.services.passages_service import _partager_les_appels

    court = {"titre": "A", "debut_ms": 0, "fin_ms": 500, "origine": "auto"}
    loin = {"titre": "B", "debut_ms": 5_000, "fin_ms": 60_000, "origine": "auto"}

    _partager_les_appels([court, loin], [])

    assert "partage_avec" not in court


def test_deplacer_une_borne_d_un_livre_lie_deplace_le_passage_partage(client, crepu):
    parapluie = passage(client, crepu, PARAPLUIE)
    segments = [s for s in CREPU["segments"] if s[2].strip(" .")]
    nouvelle_fin = next(f for _, f, _ in segments if parapluie["debut_ms"] + 10_000 < f)

    response = client.patch(
        f"/api/passages/{parapluie['id']}/fin", json={"fin_ms": nouvelle_fin}
    )

    assert response.status_code == 200
    assert passage(client, crepu, ANTIPODES)["fin_ms"] == nouvelle_fin
    assert passage(client, crepu, PARAPLUIE)["fin_ms"] == nouvelle_fin
    # le voisin suivant suit la frontière, comme pour un Passage ordinaire
    suivant = next(
        p
        for p in lire(client, crepu)["passages"]
        if p["debut_ms"] > parapluie["debut_ms"] and not p["partage_avec"]
    )
    assert suivant["debut_ms"] == nouvelle_fin


def test_le_voisin_precedent_corrige_deplace_le_passage_partage(client, crepu):
    jours = passage(client, crepu, "Jours tranquilles, brèves rencontres")
    segments = [s for s in CREPU["segments"] if s[2].strip(" .")]
    nouvelle_fin = [d for d, _, _ in segments if d < jours["fin_ms"]][-2]

    client.patch(f"/api/passages/{jours['id']}/fin", json={"fin_ms": nouvelle_fin})

    assert passage(client, crepu, ANTIPODES)["debut_ms"] == nouvelle_fin
    assert passage(client, crepu, PARAPLUIE)["debut_ms"] == nouvelle_fin


def test_figer_un_livre_lie_fige_le_passage_partage(client, db, crepu):
    traiter_les_livres(db, crepu, CREPU["resume"])
    parapluie = passage(client, crepu, PARAPLUIE)

    client.post(f"/api/passages/{parapluie['id']}/figer")

    assert passage(client, crepu, ANTIPODES)["fige"] is True
    assert passage(client, crepu, PARAPLUIE)["fige"] is True
    assert db.passages.find_one({"titre": PARAPLUIE})["fige"] is True


def test_supprimer_un_passage_partage_supprime_tous_ses_livres(client, crepu):
    from back_office_lmelp.services.passages_service import passages_service

    antipodes = passage(client, crepu, ANTIPODES)

    response = client.post(f"/api/passages/{antipodes['id']}/supprimer")

    assert response.status_code == 200
    etat = lire(client, crepu)
    assert not {PARAPLUIE, ANTIPODES} & {p["titre"] for p in etat["passages"]}
    supprimes = {s["titre"]: s for s in etat["supprimes"]}
    # la liste des supprimés dit quel livre suit lequel : un seul à restaurer
    assert supprimes[PARAPLUIE]["partage_avec"] == supprimes[ANTIPODES]["id"]
    assert supprimes[ANTIPODES]["partage_avec"] is None
    # un recalcul ne les recrée pas
    passages_service.recalculer(crepu)
    assert not {PARAPLUIE, ANTIPODES} & {
        p["titre"] for p in lire(client, crepu)["passages"]
    }


@pytest.mark.parametrize("qui", [ANTIPODES, PARAPLUIE])
def test_restaurer_un_livre_d_un_passage_partage_supprime_les_rend_tous(
    client, crepu, qui
):
    antipodes = passage(client, crepu, ANTIPODES)
    client.post(f"/api/passages/{antipodes['id']}/supprimer")
    supprimes = {s["titre"]: s for s in lire(client, crepu)["supprimes"]}

    response = client.post(f"/api/passages/{supprimes[qui]['id']}/restaurer")

    assert response.status_code == 200
    parapluie = passage(client, crepu, PARAPLUIE)
    antipodes = passage(client, crepu, ANTIPODES)
    assert parapluie["partage_avec"] == antipodes["id"]
    assert (parapluie["debut_ms"], parapluie["fin_ms"]) == (
        antipodes["debut_ms"],
        antipodes["fin_ms"],
    )
    assert not {PARAPLUIE, ANTIPODES} & {
        s["titre"] for s in lire(client, crepu)["supprimes"]
    }


def test_remettre_a_placer_un_passage_partage_remet_tous_ses_livres(client, crepu):
    from back_office_lmelp.services.passages_service import passages_service

    antipodes = passage(client, crepu, ANTIPODES)

    response = client.post(f"/api/passages/{antipodes['id']}/remettre")

    assert response.status_code == 200
    etat = lire(client, crepu)
    assert not {PARAPLUIE, ANTIPODES} & {p["titre"] for p in etat["passages"]}
    a_placer = {s["titre"] for s in etat["sans_passage"] if s["raison"] == "non_repere"}
    assert {PARAPLUIE, ANTIPODES} <= a_placer
    # un recalcul ne les remet pas
    passages_service.recalculer(crepu)
    assert not {PARAPLUIE, ANTIPODES} & {
        p["titre"] for p in lire(client, crepu)["passages"]
    }


def test_delier_coupe_le_passage_partage_en_deux_a_une_phrase(client, crepu):
    from back_office_lmelp.services.passages_service import passages_service

    parapluie = passage(client, crepu, PARAPLUIE)
    antipodes = passage(client, crepu, ANTIPODES)
    debuts_de_phrase = {debut for debut, _, _ in CREPU["segments"]}

    response = client.post(f"/api/passages/{parapluie['id']}/delier")

    assert response.status_code == 200
    parapluie_apres = passage(client, crepu, PARAPLUIE)
    antipodes_apres = passage(client, crepu, ANTIPODES)
    assert parapluie_apres["partage_avec"] is antipodes_apres["partage_avec"] is None
    # le livre délié garde le début, le suivant la fin, la coupe est une phrase
    coupe = parapluie_apres["fin_ms"]
    assert parapluie_apres["debut_ms"] == antipodes["debut_ms"]
    assert antipodes_apres["debut_ms"] == coupe
    assert antipodes_apres["fin_ms"] == antipodes["fin_ms"]
    assert coupe in debuts_de_phrase
    assert antipodes["debut_ms"] < coupe < antipodes["fin_ms"]
    assert parapluie_apres["origine"] == antipodes_apres["origine"] == "corrige"
    # un recalcul ne les relie pas
    passages_service.recalculer(crepu)
    assert passage(client, crepu, PARAPLUIE)["partage_avec"] is None


def test_delier_un_livre_au_milieu_d_un_groupe_de_trois_garde_les_deux_cotes(
    client, crepu
):
    jours = passage(client, crepu, "Jours tranquilles, brèves rencontres")
    client.post(f"/api/passages/{jours['id']}/lier")
    ordre = [p["titre"] for p in lire(client, crepu)["passages"]]
    assert ordre.index(jours["titre"]) < ordre.index(PARAPLUIE) < ordre.index(ANTIPODES)
    union = passage(client, crepu, ANTIPODES)
    parapluie = passage(client, crepu, PARAPLUIE)

    client.post(f"/api/passages/{parapluie['id']}/delier")

    jours = passage(client, crepu, jours["titre"])
    parapluie = passage(client, crepu, PARAPLUIE)
    antipodes = passage(client, crepu, ANTIPODES)
    # Jours et le Parapluie restent liés (le Parapluie porte le Passage),
    # les Antipodes repartent seuls
    assert jours["partage_avec"] == parapluie["id"]
    assert parapluie["partage_avec"] is antipodes["partage_avec"] is None
    assert (jours["debut_ms"], jours["fin_ms"]) == (
        parapluie["debut_ms"],
        parapluie["fin_ms"],
    )
    assert parapluie["debut_ms"] == union["debut_ms"]
    assert parapluie["fin_ms"] == antipodes["debut_ms"]
    assert antipodes["fin_ms"] == union["fin_ms"]


def test_delier_un_passage_partage_fige_est_refuse(client, db, crepu):
    traiter_les_livres(db, crepu, CREPU["resume"])
    parapluie = passage(client, crepu, PARAPLUIE)
    client.post(f"/api/passages/{parapluie['id']}/figer")

    response = client.post(f"/api/passages/{parapluie['id']}/delier")

    assert response.status_code == 422
    assert "figé" in response.json()["detail"]
    assert passage(client, crepu, PARAPLUIE)["partage_avec"] is not None


def test_delier_un_livre_qui_ne_partage_rien_est_refuse(client, crepu):
    antipodes = passage(client, crepu, ANTIPODES)

    response = client.post(f"/api/passages/{antipodes['id']}/delier")

    assert response.status_code == 422


def test_lier_un_livre_au_suivant_donne_l_union_des_deux_passages(client, crepu):
    ca_aussi = passage(client, crepu, "Ça aussi, ça passera")
    barthes = passage(client, crepu, "Pour Roland Barthes")

    response = client.post(f"/api/passages/{ca_aussi['id']}/lier")

    assert response.status_code == 200
    ca_aussi = passage(client, crepu, "Ça aussi, ça passera")
    barthes_apres = passage(client, crepu, "Pour Roland Barthes")
    assert (barthes_apres["debut_ms"], barthes_apres["fin_ms"]) == (
        ca_aussi["debut_ms"],
        barthes["fin_ms"],
    )
    assert (ca_aussi["debut_ms"], ca_aussi["fin_ms"]) == (
        barthes_apres["debut_ms"],
        barthes_apres["fin_ms"],
    )
    assert ca_aussi["partage_avec"] == barthes_apres["id"]
    assert ca_aussi["origine"] == barthes_apres["origine"] == "corrige"
    # le lien survit à un recalcul
    from back_office_lmelp.services.passages_service import passages_service

    passages_service.recalculer(crepu)
    assert (
        passage(client, crepu, "Ça aussi, ça passera")["partage_avec"]
        == (passage(client, crepu, "Pour Roland Barthes")["id"])
    )


def test_le_dernier_passage_ne_se_lie_a_aucun_suivant(client, crepu):
    dernier = lire(client, crepu)["passages"][-1]

    response = client.post(f"/api/passages/{dernier['id']}/lier")

    assert response.status_code == 422


def test_lier_un_livre_au_passage_partage_le_rattache_a_sa_reference(client, crepu):
    jours = passage(client, crepu, "Jours tranquilles, brèves rencontres")

    client.post(f"/api/passages/{jours['id']}/lier")

    antipodes = passage(client, crepu, ANTIPODES)
    for titre in ("Jours tranquilles, brèves rencontres", PARAPLUIE):
        lie = passage(client, crepu, titre)
        assert lie["partage_avec"] == antipodes["id"]
        assert (lie["debut_ms"], lie["fin_ms"]) == (
            antipodes["debut_ms"],
            antipodes["fin_ms"],
        )
    assert antipodes["debut_ms"] == jours["debut_ms"]


def test_un_livre_lie_dont_la_reference_disparait_garde_ses_bornes(client, db, crepu):
    from back_office_lmelp.services.passages_service import passages_service

    ca_aussi = passage(client, crepu, "Ça aussi, ça passera")
    client.post(f"/api/passages/{ca_aussi['id']}/lier")
    partage = passage(client, crepu, "Pour Roland Barthes")
    db.avis_critiques.update_one(
        {"episode_oid": crepu},
        {"$push": {"livres_ecartes": {"titre": "Pour Roland Barthes"}}},
    )

    passages_service.recalculer(crepu)

    ca_aussi = passage(client, crepu, "Ça aussi, ça passera")
    assert ca_aussi["partage_avec"] is None
    assert (ca_aussi["debut_ms"], ca_aussi["fin_ms"]) == (
        partage["debut_ms"],
        partage["fin_ms"],
    )


def test_le_passage_partage_commence_a_l_appel_du_premier_livre(client, crepu):
    jours = passage(client, crepu, "Jours tranquilles, brèves rencontres")

    # « Michel. » (3019200–3019740) appartient au Passage partagé : pas de trou
    assert passage(client, crepu, ANTIPODES)["debut_ms"] == jours["fin_ms"] == 3019200


def test_lier_deux_passages_partages_les_fusionne_dans_l_ordre_de_l_emission(
    client, crepu
):
    antipodes = passage(client, crepu, ANTIPODES)
    ca_aussi = passage(client, crepu, "Ça aussi, ça passera")

    response = client.post(f"/api/passages/{antipodes['id']}/lier")

    assert response.status_code == 200
    etat = lire(client, crepu)
    ordre = [p["titre"] for p in etat["passages"]]
    assert (
        ordre.index(PARAPLUIE)
        < ordre.index(ANTIPODES)
        < ordre.index("Ça aussi, ça passera")
    )
    reference = passage(client, crepu, "Ça aussi, ça passera")
    for titre in (PARAPLUIE, ANTIPODES):
        lie = passage(client, crepu, titre)
        assert lie["partage_avec"] == reference["id"]
        assert (lie["debut_ms"], lie["fin_ms"]) == (
            antipodes["debut_ms"],
            ca_aussi["fin_ms"],
        )


def test_lier_deux_passages_separes_par_un_trou_est_refuse(client, db, crepu):
    ca_aussi = passage(client, crepu, "Ça aussi, ça passera")
    # un trou de 30 s sépare « Ça aussi » de « Pour Roland Barthes »
    db.passages.update_one(
        {"titre": "Ça aussi, ça passera"},
        {"$set": {"fin_ms": ca_aussi["fin_ms"] - 30_000}},
    )

    response = client.post(f"/api/passages/{ca_aussi['id']}/lier")

    assert response.status_code == 422
    assert "trou" in response.json()["detail"]
    assert passage(client, crepu, "Ça aussi, ça passera")["partage_avec"] is None
