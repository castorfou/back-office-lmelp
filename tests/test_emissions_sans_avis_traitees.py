"""Tuile « Émissions sans avis » : seulement les émissions passées par Livres et Auteurs.

Une émission sans avis dont l'épisode n'a pas encore été traité dans Livres et Auteurs
figure déjà dans « Avis critiques sans analyse » : elle ne doit pas être comptée deux
fois. Elle est passée par Livres et Auteurs quand toutes ses entrées
`livresauteurs_cache` sont au statut `mongo` (« ✅ Traité »).
"""

from datetime import datetime
from unittest.mock import MagicMock

import mongomock
import pytest
from bson import ObjectId

from back_office_lmelp.services.stats_service import StatsService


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


def _emission(db, avec_avis=False, statuts=()):
    """Crée une émission (format réel : episode_id ObjectId, *_oid String)."""
    episode_id = ObjectId()
    emission_id = db.emissions.insert_one(
        {
            "episode_id": episode_id,
            "date": datetime(2026, 11, 29),
            "avis_ids": [],
        }
    ).inserted_id
    if avec_avis:
        db.avis.insert_one(
            {"emission_oid": str(emission_id), "livre_titre_extrait": "Un livre"}
        )
    for i, statut in enumerate(statuts):
        db.livresauteurs_cache.insert_one(
            {"episode_oid": str(episode_id), "titre": f"Livre {i}", "status": statut}
        )
    return emission_id


def test_compte_une_emission_sans_avis_dont_tous_les_livres_sont_traites(db, stats):
    _emission(db, statuts=["mongo", "mongo"])

    assert stats._count_emissions_sans_avis() == 1


def test_ignore_une_emission_pas_encore_passee_par_livres_et_auteurs(db, stats):
    _emission(db)

    assert stats._count_emissions_sans_avis() == 0


def test_ignore_une_emission_dont_un_livre_n_est_pas_traite(db, stats):
    _emission(db, statuts=["mongo", "suggested"])

    assert stats._count_emissions_sans_avis() == 0


def test_ignore_une_emission_qui_a_des_avis(db, stats):
    _emission(db, avec_avis=True, statuts=["mongo"])

    assert stats._count_emissions_sans_avis() == 0


def test_compte_chaque_emission_concernee(db, stats):
    _emission(db, statuts=["mongo"])
    _emission(db, statuts=["mongo", "mongo", "mongo"])
    _emission(db)
    _emission(db, statuts=["not_found"])
    _emission(db, avec_avis=True, statuts=["mongo"])

    assert stats._count_emissions_sans_avis() == 2
