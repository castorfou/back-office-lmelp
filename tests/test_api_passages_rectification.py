"""Rectification des noms d'auteur dans les Segments d'une émission (Issue #500).

Whisper a écrit « Laurent Godet » pour Laurent Gaudé dans l'émission du
23/06/2024. L'entrée validée du cache livres-auteurs garde la paire
« Laurent Godet » (écriture du résumé) → l'auteur en base « Laurent Gaudé » :
la Rectification montre et fait chercher « Gaudé » là où whisper a écrit
« Godet », sans jamais modifier `episode_segments`.

Les routes tournent sur une base mongomock branchée sur le vrai
`mongodb_service` (vrais filtres, vrais types), avec le témoin complet du
23/06/2024 extrait de la prod.
"""

import copy
from collections.abc import Iterator
from typing import Any
from unittest.mock import patch

import mongomock
import pytest
from fastapi.testclient import TestClient

from tests.fixtures.passages_temoin_complet import charger_temoin


# heure du Segment de 14:23 : « Le roman suivant est signé Laurent Godet… »
SEGMENT_14_23_MS = 863_360
TITRE_GAUDE = "Terrasses ou Notre long baiser si longtemps retardé"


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
    return charger_temoin(db)


def recalculer_sans_corrections(db: Any, episode: str) -> None:
    """Repère de nouveau toute l'émission, sans Passage corrigé à la main."""
    from back_office_lmelp.services.passages_service import passages_service

    db.passages.delete_many({"episode_oid": episode})
    passages_service.recalculer(episode)


def passage_de(client: TestClient, episode: str, titre: str) -> dict[str, Any]:
    data = client.get(f"/api/episodes/{episode}/passages").json()
    return next(p for p in data["passages"] if p["titre"] == titre)


def test_le_passage_du_livre_de_laurent_gaude_couvre_sa_presentation_a_14_23(
    client, db, episode
):
    recalculer_sans_corrections(db, episode)

    passage = passage_de(client, episode, TITRE_GAUDE)

    # et non plus le sommaire (22,7 s → 304,6 s), où « Gaudet » est cité
    assert passage["debut_ms"] <= SEGMENT_14_23_MS < passage["fin_ms"]


def segment_a(data: dict[str, Any], debut_ms: int) -> tuple[int, str]:
    """Index et texte du Segment qui commence à `debut_ms`."""
    return next(
        (i, texte)
        for i, (debut, _, texte) in enumerate(data["segments"])
        if debut == debut_ms
    )


def test_l_api_montre_gaude_a_14_23_et_garde_l_ecriture_de_whisper(client, episode):
    data = client.get(f"/api/episodes/{episode}/passages").json()

    index, texte = segment_a(data, SEGMENT_14_23_MS)
    assert texte == (
        "Le roman suivant est signé Laurent Gaudé, "
        "qui fut lauréat du Goncourt il y a 20 ans pile,"
    )
    rectification = next(r for r in data["rectifications"] if r["segment"] == index)
    assert rectification == {
        "segment": index,
        "position": texte.index("Gaudé"),
        "whisper": "Godet",
        "rectifie": "Gaudé",
    }


def test_seuls_les_mots_qui_different_de_l_auteur_en_base_sont_rectifies(
    client, episode
):
    data = client.get(f"/api/episodes/{episode}/passages").json()

    # « Déborah Lévy » → « Deborah Levy », « Trévanian » → « Trevanian » :
    # une différence d'accent seule ne produit rien
    assert {(r["whisper"], r["rectifie"]) for r in data["rectifications"]} == {
        ("Godet", "Gaudé"),
        ("Hazard", "Azar"),
        ("Nafizi", "Nafisi"),
        ("Terrasse", "Terrasses"),
    }
    # le sommaire garde « Gaudet », que le résumé n'a jamais écrit
    _, sommaire = segment_a(data, 25_000)
    assert sommaire == "les nouveaux romans de Laurent Gaudet,"


def test_un_autre_auteur_valide_n_est_pas_une_rectification(client, db, episode):
    """La validation a retenu un autre auteur (« Henri Matisse » validé en
    « Pierre Courthion », l'auteur du livre d'entretiens) : ce n'est pas un nom
    mal écrit, « Godet » ne devient pas « Thomas »."""
    chantal_thomas = db.auteurs.find_one({"nom": "Chantal Thomas"})
    db.livresauteurs_cache.update_one(
        {"episode_oid": episode, "auteur": "Laurent Godet"},
        {"$set": {"author_id": chantal_thomas["_id"]}},
    )

    data = client.get(f"/api/episodes/{episode}/passages").json()

    assert "Godet" not in {r["whisper"] for r in data["rectifications"]}


def test_lire_et_recalculer_ne_modifient_jamais_la_transcription(client, db, episode):
    from back_office_lmelp.services.passages_service import passages_service

    avant = copy.deepcopy(db.episode_segments.find_one({"episode_oid": episode}))

    client.get(f"/api/episodes/{episode}/passages")
    passages_service.recalculer(episode)

    assert db.episode_segments.find_one({"episode_oid": episode}) == avant


def test_une_entree_sans_livre_valide_ne_rectifie_rien(client, db, episode):
    """Validation annulée : l'entrée perd son livre, la Rectification disparaît
    à la lecture suivante."""
    db.livresauteurs_cache.update_one(
        {"episode_oid": episode, "auteur": "Laurent Godet"},
        {"$set": {"book_id": None, "author_id": None, "status": "not_found"}},
    )

    data = client.get(f"/api/episodes/{episode}/passages").json()

    assert "Godet" not in {r["whisper"] for r in data["rectifications"]}
    _, texte = segment_a(data, SEGMENT_14_23_MS)
    assert "Laurent Godet" in texte


def test_une_entree_non_validee_ne_rectifie_rien_meme_avec_livre_et_auteur(
    client, db, episode
):
    """Seule une entrée validée (`status: "mongo"`) rectifie : une suggestion
    Babelio en attente porte déjà `book_id`/`author_id` sans être validée."""
    db.livresauteurs_cache.update_one(
        {"episode_oid": episode, "auteur": "Laurent Godet"},
        {"$set": {"status": "verified"}},
    )

    data = client.get(f"/api/episodes/{episode}/passages").json()

    assert {"Godet", "Terrasse"}.isdisjoint(
        {r["whisper"] for r in data["rectifications"]}
    )


def test_sans_segments_la_reponse_ne_change_pas(client, episode):
    data = client.get(f"/api/episodes/{episode}/passages?segments=false").json()

    assert data["segments"] == []
    assert "rectifications" not in data


# heure du Segment de 14:27 : « … « Terrasse » ou « Notre baiser si longtemps
# retardé ». », titre en base « Terrasses ou Notre long baiser… » (Issue #501)
SEGMENT_14_27_MS = 867_800


def test_l_api_montre_terrasses_a_14_27_sans_ajouter_long(client, episode):
    data = client.get(f"/api/episodes/{episode}/passages").json()

    index, texte = segment_a(data, SEGMENT_14_27_MS)
    # « long », absent de l'audio, n'est jamais ajouté
    assert texte == (
        "et qui publie en ce printemps « Terrasses » ou "
        "« Notre baiser si longtemps retardé »."
    )
    assert next(r for r in data["rectifications"] if r["segment"] == index) == {
        "segment": index,
        "position": texte.index("Terrasses"),
        "whisper": "Terrasse",
        "rectifie": "Terrasses",
    }


def test_un_mot_de_titre_isole_n_est_pas_rectifie(client, episode):
    """Comme « ours » pour « Peau d'ours » validé en « Peau d'ourse » : un mot
    de titre n'est rectifié que voisin d'un autre mot du même titre."""
    data = client.get(f"/api/episodes/{episode}/passages").json()

    # « terrasse » sans autre mot de « Terrasses ou Notre long baiser… »
    _, cafe = segment_a(data, 2_407_780)
    assert cafe == "C'est la question que je me pose à la terrasse d'un café."
    # le titre « Comme », validé en « Cosme », n'a pas d'autre mot : les
    # dizaines de « comme » de l'émission restent tels quels
    _, repas = segment_a(data, 109_780)
    assert "c'est comme un repas" in repas
    assert "Cosme" not in {r["rectifie"] for r in data["rectifications"]}
    # alors que « Terrasse, où notre baiser… » est bien rectifié
    _, annonce = segment_a(data, 1_374_980)
    assert annonce.startswith("Terrasses, où notre baiser")
