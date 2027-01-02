"""Livres et scores de lmelp reçus dans un vrai Calibre (Issue #561)."""

import re

import pytest
from faux_lmelp import CHEMIN, LIVRES


DATE = r"\d+(er)? \w+ \d{4} à \d\d:\d\d"


def test_les_scores_arrivent_au_demarrage(calibre, lmelp) -> None:
    vu = calibre.lancer("scores")

    assert vu["au_demarrage"]["donnees"]["livres"] == LIVRES
    (_, actualiser, etat, _, reglages) = vu["au_demarrage"]["menu"]
    assert actualiser == ["Actualiser", True]
    assert re.fullmatch(f"Scores du {DATE}", etat[0])
    assert etat[1] is False  # une information, pas une action
    assert reglages == ["Réglages…", True]
    assert vu["pendant"]["menu"][1] == ["Actualiser", False]
    assert vu["pendant"]["menu"][2][0] == "Actualisation en cours…"
    assert lmelp.appels == [CHEMIN, CHEMIN]  # démarrage et « Actualiser »
    assert (
        vu["apres"]["donnees"]["recus_le"] > vu["au_demarrage"]["donnees"]["recus_le"]
    )
    assert vu["apres"]["livres_modifies"] == vu["au_demarrage"]["livres_modifies"]


@pytest.mark.parametrize(
    ("code", "message"), [(None, "lmelp injoignable"), (503, "Erreur de lmelp")]
)
def test_une_panne_garde_les_derniers_scores(calibre, lmelp, code, message) -> None:
    lmelp.codes = [200, code]

    vu = calibre.lancer("scores")

    assert vu["apres"]["donnees"] == vu["au_demarrage"]["donnees"]
    assert vu["apres"]["donnees"]["livres"] == LIVRES
    etat = vu["apres"]["menu"][2][0]
    assert re.fullmatch(f"{message}, scores du {DATE}", etat)
    assert vu["apres"]["barre_d_etat"] == etat


def test_calibre_ne_se_fige_pas_pendant_dix_secondes_d_attente(calibre, lmelp) -> None:
    lmelp.attente = 10

    vu = calibre.lancer("lmelp_lent")

    assert vu["duree"] > 5
    assert vu["plus_long_blocage"] < 1
    assert vu["menu"][2].startswith("Scores du ")


def test_changer_l_adresse_redemande_les_scores(calibre, lmelp) -> None:
    vu = calibre.lancer("nouvelle_adresse")

    assert vu["appel_inutile"] is False
    assert len(lmelp.appels) == 2
    assert vu["apres"]["recus_le"] > vu["avant"]["recus_le"]
