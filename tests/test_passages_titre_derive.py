"""Le titre du résumé dérive du titre validé : le livre garde son identité (Issue #481).

Émission du 07/09/2025 : le résumé cite « Grégory Lefloc | Peau d'ours » ; le
livre en base est « Peau d'ourse » de « Grégory Le Floch », validé et lié à
l'épisode. La correction des passages affichait les noms du résumé, sans id de
livre. Routes réelles, vrai `mongodb_service` sur mongomock, données de la prod.
"""

from collections.abc import Iterator
from datetime import datetime
from typing import Any
from unittest.mock import patch

import mongomock
import pytest
from bson import ObjectId
from fastapi.testclient import TestClient


RESUME = (
    "## 2. COUPS DE CŒUR DES CRITIQUES du 7 septembre 2025\n\n"
    "| Auteur | Titre | Éditeur | Critique | Note | Commentaire |\n"
    "|--------|-------|---------|----------|------|-------------|\n"
    "| Grégory Lefloc | Peau d'ours | Seuil | Elisabeth Philippe | 9.0 | Singulier |\n"
)


@pytest.fixture
def db() -> Iterator[Any]:
    from back_office_lmelp.services.mongodb_service import mongodb_service

    base: Any = mongomock.MongoClient().db
    with patch.multiple(
        mongodb_service,
        db=base,
        episodes_collection=base.episodes,
        avis_critiques_collection=base.avis_critiques,
        livresauteurs_cache_collection=base.livresauteurs_cache,
        livres_collection=base.livres,
        auteurs_collection=base.auteurs,
    ):
        yield base


@pytest.fixture
def client(db: Any) -> TestClient:
    from back_office_lmelp.app import app

    return TestClient(app)


def test_le_livre_du_resume_retrouve_son_livre_en_base(
    client: TestClient, db: Any
) -> None:
    episode = str(db.episodes.insert_one({"date": datetime(2025, 9, 7)}).inserted_id)
    auteur = db.auteurs.insert_one({"nom": "Grégory Le Floch"}).inserted_id
    livre = db.livres.insert_one(
        {"titre": "Peau d'ourse", "auteur_id": auteur, "episodes": [episode]}
    ).inserted_id
    db.livresauteurs_cache.insert_one(
        {
            "episode_oid": episode,
            "book_id": livre,
            "auteur": "Grégory Le Floch",
            "titre": "Peau d'ourse",
            "validated_title": "Peau d'ourse",
        }
    )
    db.avis_critiques.insert_one(
        {"episode_oid": episode, "summary": RESUME, "livres_ecartes": []}
    )
    assert isinstance(livre, ObjectId)

    etat = client.get(f"/api/episodes/{episode}/passages?segments=false").json()

    [livre_sans_passage] = etat["sans_passage"]
    assert livre_sans_passage["livre_id"] == str(livre)
    assert livre_sans_passage["titre"] == "Peau d'ourse"
    assert livre_sans_passage["auteur"] == "Grégory Le Floch"


def test_le_titre_du_resume_garde_en_cache_relie_le_livre_sans_ressemblance(
    client: TestClient, db: Any
) -> None:
    """Issue #482 : le titre du résumé s'éloigne trop du titre validé pour que
    la ressemblance suffise ; le cache le garde dans `titre_resume`."""
    episode = str(db.episodes.insert_one({"date": datetime(2025, 9, 7)}).inserted_id)
    auteur = db.auteurs.insert_one({"nom": "Grégory Le Floch"}).inserted_id
    livre = db.livres.insert_one(
        {"titre": "Kichta", "auteur_id": auteur, "episodes": []}
    ).inserted_id
    db.livresauteurs_cache.insert_one(
        {
            "episode_oid": episode,
            "book_id": livre,
            "auteur": "Grégory Le Floch",
            "titre": "Kichta",
            "titre_resume": "Peau d'ours",
            "validated_title": "Kichta",
        }
    )
    db.avis_critiques.insert_one(
        {"episode_oid": episode, "summary": RESUME, "livres_ecartes": []}
    )

    etat = client.get(f"/api/episodes/{episode}/passages?segments=false").json()

    [livre_sans_passage] = etat["sans_passage"]
    assert livre_sans_passage["livre_id"] == str(livre)
    assert livre_sans_passage["titre"] == "Kichta"
    assert livre_sans_passage["auteur"] == "Grégory Le Floch"


RESUME_4_JOURS = (
    "## 1. LIVRES DISCUTÉS AU PROGRAMME du 7 décembre 2025\n\n"
    "| Auteur | Titre | Éditeur | Avis détaillés des critiques | Note moyenne | Nb critiques | Coup de cœur | Chroniqueurs |\n"
    "|--------|-------|---------|------------------------------|--------------|--------------|--------------|-------------|\n"
    "| Ramsès Kefi | 4 jours sans ma mère | Grasset | Bon livre | 7.0 | 1 | | |\n"
)


def _episode_4_jours(db: Any, resume: str = RESUME_4_JOURS) -> tuple[str, ObjectId]:
    """Épisode du 07/12/2025 : le livre est validé sous « Quatre jours sans ma
    mère », le résumé redit « 4 jours » (données de la prod)."""
    episode = str(db.episodes.insert_one({"date": datetime(2025, 12, 7)}).inserted_id)
    auteur = db.auteurs.insert_one({"nom": "Ramsès Kéfi"}).inserted_id
    livre = db.livres.insert_one(
        {
            "titre": "Quatre jours sans ma mère",
            "auteur_id": auteur,
            "episodes": [episode],
        }
    ).inserted_id
    db.livresauteurs_cache.insert_one(
        {
            "episode_oid": episode,
            "book_id": livre,
            "auteur": "Ramsès Kéfi",
            "titre": "Quatre jours sans ma mère",
            "validated_title": "Quatre jours sans ma mère",
            "status": "mongo",
        }
    )
    db.avis_critiques.insert_one(
        {"episode_oid": episode, "summary": resume, "livres_ecartes": []}
    )
    return episode, livre


def test_une_ligne_sans_titre_connu_retrouve_son_livre_par_l_auteur(
    client: TestClient, db: Any
) -> None:
    """Issue #482 : « 4 jours » ne ressemble pas à « Quatre jours », mais un seul
    livre traité de l'émission a cet auteur."""
    episode, livre = _episode_4_jours(db)

    etat = client.get(f"/api/episodes/{episode}/passages?segments=false").json()

    [ligne] = etat["sans_passage"]
    assert ligne["livre_id"] == str(livre)
    assert ligne["titre"] == "Quatre jours sans ma mère"
    assert ligne["auteur"] == "Ramsès Kéfi"


def test_deux_livres_du_meme_auteur_ne_sont_pas_departages(
    client: TestClient, db: Any
) -> None:
    """Un auteur, deux livres traités : on ne devine pas, la ligne reste à valider."""
    episode, livre = _episode_4_jours(db)
    auteur = db.livres.find_one({"_id": livre})["auteur_id"]
    autre = db.livres.insert_one(
        {"titre": "Autre roman", "auteur_id": auteur, "episodes": [episode]}
    ).inserted_id
    db.livresauteurs_cache.insert_one(
        {
            "episode_oid": episode,
            "book_id": autre,
            "auteur": "Ramsès Kéfi",
            "titre": "Autre roman",
            "status": "mongo",
        }
    )

    etat = client.get(f"/api/episodes/{episode}/passages?segments=false").json()

    [ligne] = etat["sans_passage"]
    assert ligne["livre_id"] is None


def test_un_passage_fige_sous_l_ancien_titre_retrouve_son_livre(
    client: TestClient, db: Any
) -> None:
    """Le Passage figé garde « 4 jours… » mais n'a pas de `livre_oid` : il doit
    sortir relié au livre, comme la ligne du résumé."""
    episode, livre = _episode_4_jours(db)
    db.passages.insert_one(
        {
            "episode_oid": episode,
            "titre": "4 jours sans ma mère",
            "livre_oid": None,
            "debut_ms": 780000,
            "fin_ms": 1262000,
            "origine": "corrige",
            "fige": True,
            "supprime": False,
        }
    )

    etat = client.get(f"/api/episodes/{episode}/passages?segments=false").json()

    [passage] = etat["passages"]
    assert passage["livre_id"] == str(livre)
    assert passage["titre"] == "Quatre jours sans ma mère"


RESUME_KRIMI = (
    "## 1. LIVRES DISCUTÉS AU PROGRAMME du 6 avril 2025\n\n"
    "| Auteur | Titre | Éditeur | Avis détaillés des critiques | Note moyenne | Nb critiques | Coup de cœur | Chroniqueurs |\n"
    "|--------|-------|---------|------------------------------|--------------|--------------|--------------|-------------|\n"
    "| Thibaut Vermot et Alex W. Inker | Crimey | Sarbacane | Bon livre | 7.0 | 1 | | Rebecca Manzoni |\n"
)


def test_un_co_auteur_mal_orthographie_retrouve_son_livre(
    client: TestClient, db: Any
) -> None:
    """Issue #486 : le résumé dit « Thibaut Vermot et Alex W. Inker / Crimey », le
    cache « Thibaut Vermeaux et Alex W. Inker / Krimi », Babelio et la validation
    « Alex W. Inker » seul. Un des co-auteurs suffit à relier la ligne au livre."""
    episode = str(db.episodes.insert_one({"date": datetime(2025, 4, 6)}).inserted_id)
    auteur = db.auteurs.insert_one({"nom": "Alex W. Inker"}).inserted_id
    livre = db.livres.insert_one(
        {"titre": "Krimi", "auteur_id": auteur, "episodes": [episode]}
    ).inserted_id
    db.livresauteurs_cache.insert_one(
        {
            "episode_oid": episode,
            "book_id": livre,
            "auteur": "Thibaut Vermeaux et Alex W. Inker",
            "titre": "Krimi",
            "suggested_author": "Alex W. Inker",
            "validated_author": "Alex W. Inker",
            "validated_title": "Krimi",
            "status": "mongo",
        }
    )
    db.avis_critiques.insert_one(
        {"episode_oid": episode, "summary": RESUME_KRIMI, "livres_ecartes": []}
    )

    etat = client.get(f"/api/episodes/{episode}/passages?segments=false").json()

    [ligne] = etat["sans_passage"]
    assert ligne["livre_id"] == str(livre)
    assert ligne["titre"] == "Krimi"
    assert ligne["auteur"] == "Alex W. Inker"
