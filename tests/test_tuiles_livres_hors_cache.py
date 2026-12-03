"""Tuiles du dashboard : un livre du résumé sans entrée de cache n'est pas traité.

Émission du 06/09/2026 : « Un autre pareil » (titre inventé par le LLM) avait été
retiré du cache avant l'existence du registre `livres_ecartes`. Livres et Auteurs
l'affiche non traité et sa pastille est rouge ; l'émission compte donc dans
« Avis critiques sans analyse », jamais dans « Émissions sans avis » : une émission
n'est que dans une tuile.
"""

from datetime import datetime
from unittest.mock import MagicMock

import mongomock
import pytest
from bson import ObjectId

from back_office_lmelp.services.stats_service import StatsService


RESUME = """## 1. LIVRES DISCUTÉS AU PROGRAMME

| Auteur | Titre | Éditeur | Avis détaillés des critiques | Note moyenne | Nb critiques | Coup de cœur | Chef d'œuvre |
|--------|-------|---------|------------------------------|--------------|-------------|-------------|-------------|
| Lucie Rico | Mais que fait ce sang sur le pull de Jennifer ? | POL | **Arnaud Viviant**: J'ai adoré. Note: 9 | 9.0 | 1 | | |
| Lucie Rico | Un autre pareil | POL | **Mentionné uniquement dans l'introduction, pas discuté par plusieurs critiques.** |  |  |  |  |

## 2. COUPS DE CŒUR DES CRITIQUES

| Auteur | Titre | Éditeur | Critique | Note | Commentaire |
|--------|-------|---------|----------|------|-------------|
| Derf Backderf | Les Dissidents | Ça et là | (Animateur, nom non précisé) | 8 | BD documentaire |
"""

TRAITES = [
    ("Mais que fait ce sang sur le pull de Jennifer ?", "Lucie Rico"),
    ("Les Dissidents", "Derf Backderf"),
]


@pytest.fixture
def db():
    return mongomock.MongoClient().masque_et_la_plume


@pytest.fixture
def stats(db):
    service = StatsService()
    mongodb = MagicMock()
    mongodb.get_collection.side_effect = lambda name: db[name]
    service.mongodb_service = mongodb
    return service


def _emission(db, cache=TRAITES, livres_ecartes=None):
    """Épisode + résumé + cache (tout « mongo ») + émission sans avis."""
    episode_id = db.episodes.insert_one(
        {"titre": "Haenel, Bellanger, Rico…", "date": datetime(2026, 9, 6)}
    ).inserted_id
    avis = {"episode_oid": str(episode_id), "summary": RESUME}
    if livres_ecartes is not None:
        avis["livres_ecartes"] = livres_ecartes
    db.avis_critiques.insert_one(avis)
    for titre, auteur in cache:
        db.livresauteurs_cache.insert_one(
            {
                "episode_oid": str(episode_id),
                "titre": titre,
                "auteur": auteur,
                "status": "mongo",
                "book_id": ObjectId(),
            }
        )
    db.emissions.insert_one({"episode_id": episode_id, "avis_ids": []})


def test_un_livre_du_resume_hors_cache_compte_dans_avis_sans_analyse(db, stats):
    _emission(db)

    assert stats._count_avis_critiques_without_analysis() == 1
    assert stats._count_emissions_sans_avis() == 0


def test_un_titre_ecarte_ne_compte_plus_dans_avis_sans_analyse(db, stats):
    _emission(
        db,
        livres_ecartes=[
            {
                "titre": "Un autre pareil",
                "auteur": "Lucie Rico",
                "ecarte_le": datetime(2026, 12, 3),
            }
        ],
    )

    assert stats._count_avis_critiques_without_analysis() == 0
    assert stats._count_emissions_sans_avis() == 1


def test_un_episode_sans_cache_reste_compte_une_fois(db, stats):
    _emission(db, cache=[])

    assert stats._count_avis_critiques_without_analysis() == 1
    assert stats._count_emissions_sans_avis() == 0
