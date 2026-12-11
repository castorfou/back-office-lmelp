"""Script de mesure du repérage des Passages, lancé sur le témoin du 23/06/2024
(Issue #498).

Le témoin est extrait de la base de prod : ses Passages corrigés à la main
sont la référence. Whisper y a écrit « Laurent Godet » pour Laurent Gaudé :
reconnu à la prononciation, son nom place le Passage du livre sur sa
présentation (14:23), et non dans le sommaire, avec ou sans Rectification.
"""

import copy
from collections.abc import Iterator
from typing import Any
from unittest.mock import MagicMock, patch

import mongomock
import pytest

from scripts import mesure_reperage_passages as mesure
from tests.fixtures.passages_temoin_complet import charger_temoin


# l'émission du 23/06/2024 (episodes._id)
EPISODE = "678cce6fa414f229887780c3"  # pragma: allowlist secret
COLLECTIONS = (
    "episodes",
    "episode_segments",
    "avis_critiques",
    "emissions",
    "livresauteurs_cache",
    "livres",
    "auteurs",
    "passages",
)


@pytest.fixture
def db() -> Iterator[Any]:
    base: Any = mongomock.MongoClient().masque_et_la_plume
    charger_temoin(base)
    yield base


def contenu(db: Any) -> dict[str, list[dict[str, Any]]]:
    return {c: copy.deepcopy(list(db[c].find())) for c in COLLECTIONS}


def test_sans_rectification_le_livre_de_laurent_gaude_quitte_le_sommaire(db):
    [emission] = mesure.mesurer(db)

    resultat = emission.par_variante["sans Rectification"]
    terrasse = next(b for b in resultat.bornes if b.titre.startswith("Terrasse"))
    assert terrasse.corrige_debut_ms == 863_140  # 14:23, présentation du livre
    assert terrasse.repere_debut_ms is not None
    assert terrasse.repere_fin_ms is not None
    # le Passage repéré couvre la présentation du livre (14:23)
    assert terrasse.repere_debut_ms <= terrasse.corrige_debut_ms
    assert terrasse.corrige_debut_ms < terrasse.repere_fin_ms
    # les trois Passages corrigés à la main de l'émission
    assert sorted(b.titre for b in resultat.bornes) == [
        "Journal d'Arizona",
        "Les règles du Mikado",
        "Terrasse, où notre baiser si longtemps retardé",
    ]


def test_la_rectification_n_ajoute_rien_quand_la_prononciation_a_suffi(db):
    [emission] = mesure.mesurer(db)

    sans = emission.par_variante["sans Rectification"]
    avec = emission.par_variante["avec Rectification"]
    assert avec.bornes == sans.bornes
    bilan = mesure.bilan([emission], "avec Rectification", "sans Rectification")
    assert bilan.ameliorees == []
    assert bilan.degradees == []


def test_le_script_lance_sur_le_temoin_affiche_ses_chiffres_sans_rien_ecrire(
    db, capsys
):
    avant = contenu(db)
    client = MagicMock()
    client.__getitem__.return_value = db

    with patch("pymongo.MongoClient", return_value=client):
        assert mesure.main(["--mongo-url", "mongodb://temoin"]) == 0

    sortie = capsys.readouterr().out
    assert EPISODE in sortie
    assert "Passages trouvés" in sortie
    assert "livres sans Passage" in sortie
    assert contenu(db) == avant


def test_une_variante_qui_perd_des_livres_est_comptee_degradee(db):
    sans_segments = mesure.Variante("sans segments", lambda service, oid, s: [])
    variantes = [mesure.SANS_RECTIFICATION, sans_segments]

    mesures = mesure.mesurer(db, variantes)

    bilan = mesure.bilan(mesures, "sans segments", "sans Rectification")
    assert bilan.degradees == [EPISODE]
    assert bilan.ameliorees == []
    assert bilan.trouves == 0
