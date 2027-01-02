"""Règles du plugin Calibre : sans Calibre ni Qt (Issue #559)."""

import pytest
from regles.adresse import AdresseInvalideError, adresse_de_depart, normaliser

from tests.fixtures.adresses_lmelp import ACCEPTEES, REFUSEES


def test_au_premier_demarrage_l_adresse_du_zip_est_reprise() -> None:
    assert adresse_de_depart("", "https://lmelp.exemple.fr") == (
        "https://lmelp.exemple.fr"
    )


def test_une_mise_a_jour_garde_l_adresse_des_reglages() -> None:
    assert adresse_de_depart("http://nas:8080", "https://lmelp.exemple.fr") == (
        "http://nas:8080"
    )


@pytest.mark.parametrize("inscrite", [None, "", "pas une adresse", 12])
def test_sans_adresse_valable_dans_le_zip_le_reglage_reste_vide(
    inscrite: object,
) -> None:
    assert adresse_de_depart("", inscrite) == ""


@pytest.mark.parametrize(("saisie", "attendue"), ACCEPTEES)
def test_adresse_acceptee(saisie: str, attendue: str) -> None:
    assert normaliser(saisie) == attendue


@pytest.mark.parametrize("saisie", REFUSEES)
def test_adresse_refusee_avec_un_message(saisie: str) -> None:
    with pytest.raises(AdresseInvalideError, match="http"):
        normaliser(saisie)
