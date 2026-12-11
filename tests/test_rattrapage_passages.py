"""Script de rattrapage des Passages, lancé sur le témoin du 23/06/2024
(Issue #502).

Le rattrapage recalcule les Passages de chaque émission qui a des Segments,
par le recalcul habituel (`passages_service.recalculer()`), donc avec ses
protections : un Passage corrigé, figé ou supprimé en sort intact.
"""

import copy
from collections.abc import Iterator
from typing import Any
from unittest.mock import MagicMock, patch

import mongomock
import pytest

from scripts import rattrapage_passages as rattrapage
from tests.fixtures.passages_temoin_complet import charger_temoin


# l'émission du 23/06/2024 (episodes._id)
EPISODE = "678cce6fa414f229887780c3"  # pragma: allowlist secret
# un Passage figé (corrigé), un corrigé, et un Passage auto supprimé à la main
MIKADO_FIGE = "6b0b7edd554fdf422f1dd5f3"  # pragma: allowlist secret
TERRASSE_CORRIGE = "6b1c147961799cd04a944de7"  # pragma: allowlist secret
HOT_MILK = "6b0b7edd554fdf422f1dd5f6"  # pragma: allowlist secret
# une émission dont les Segments sont illisibles : son recalcul échoue
EMISSION_EN_ERREUR = "000000000000000000000001"  # pragma: allowlist secret


@pytest.fixture
def db() -> Iterator[Any]:
    base: Any = mongomock.MongoClient().masque_et_la_plume
    charger_temoin(base)
    yield base


def _passage(db: Any, passage_id: str) -> dict[str, Any]:
    from bson import ObjectId

    return dict(db.passages.find_one({"_id": ObjectId(passage_id)}))


def _passages_auto(db: Any) -> set[Any]:
    """Les ids des Passages repérés automatiquement et non supprimés."""
    return {p["_id"] for p in db.passages.find({"origine": "auto", "supprime": False})}


def _supprimer_hot_milk(db: Any) -> None:
    from bson import ObjectId

    db.passages.update_one({"_id": ObjectId(HOT_MILK)}, {"$set": {"supprime": True}})


def test_le_rattrapage_garde_intacts_les_passages_corriges_figes_et_supprimes(db):
    _supprimer_hot_milk(db)
    proteges = (MIKADO_FIGE, TERRASSE_CORRIGE, HOT_MILK)
    avant = {p: copy.deepcopy(_passage(db, p)) for p in proteges}
    assert avant[MIKADO_FIGE]["fige"] is True
    auto_avant = _passages_auto(db)

    compte_rendu = rattrapage.rattraper(db)

    assert compte_rendu.traitees == [EPISODE]
    assert compte_rendu.erreurs == []
    for passage_id, document in avant.items():
        assert _passage(db, passage_id) == document
    # le Passage supprimé n'est pas recréé : Hot Milk n'a que son document supprimé
    hot_milk = list(db.passages.find({"episode_oid": EPISODE, "titre": "Hot Milk"}))
    assert [p["supprime"] for p in hot_milk] == [True]
    # les Passages auto, eux, ont bien été recalculés
    auto_apres = _passages_auto(db)
    assert auto_apres
    assert auto_apres.isdisjoint(auto_avant)


def test_une_erreur_sur_une_emission_n_arrete_pas_les_autres(db):
    # Segments sans bornes : le recalcul de cette émission lève une erreur
    db.episode_segments.insert_one(
        {"episode_oid": EMISSION_EN_ERREUR, "segments": [{"texte": "illisible"}]}
    )
    auto_avant = _passages_auto(db)

    compte_rendu = rattrapage.rattraper(db)

    assert [oid for oid, _ in compte_rendu.erreurs] == [EMISSION_EN_ERREUR]
    assert compte_rendu.traitees == [EPISODE]
    assert _passages_auto(db).isdisjoint(auto_avant)


def _lancer(db: Any, *arguments: str) -> int:
    client = MagicMock()
    client.__getitem__.return_value = db
    with patch("pymongo.MongoClient", return_value=client):
        return int(rattrapage.main(["--mongo-url", "mongodb://temoin", *arguments]))


def test_sans_ecrire_le_script_liste_les_emissions_et_n_ecrit_rien(db, capsys):
    avant = copy.deepcopy(list(db.passages.find()))

    assert _lancer(db) == 0

    sortie = capsys.readouterr().out
    assert EPISODE in sortie
    assert "--ecrire" in sortie
    assert list(db.passages.find()) == avant


def test_avec_ecrire_le_script_affiche_son_compte_rendu(db, capsys):
    db.episode_segments.insert_one(
        {"episode_oid": EMISSION_EN_ERREUR, "segments": [{"texte": "illisible"}]}
    )
    auto_avant = _passages_auto(db)

    assert _lancer(db, "--ecrire") == 1

    sortie = capsys.readouterr().out
    assert "Émissions traitées : 1" in sortie
    assert "Erreurs : 1" in sortie
    assert EMISSION_EN_ERREUR in sortie
    assert _passages_auto(db).isdisjoint(auto_avant)
