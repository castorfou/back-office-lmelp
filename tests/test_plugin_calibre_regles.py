"""Règles du plugin Calibre : sans Calibre ni Qt (Issues #559, #561)."""

import json
from datetime import datetime
from typing import Any
from urllib.error import HTTPError, URLError

import pytest
from regles.adresse import AdresseInvalideError, adresse_de_depart, normaliser
from regles.donnees import (
    ERREUR,
    INJOIGNABLE,
    ReponseInvalideError,
    etat,
    lire_reponse,
    panne,
)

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


LIVRE: dict[str, Any] = {
    "calibre_id": 12,
    "livre_id": "65f0c0ffee0000000000abcd",
    "url_babelio": "https://www.babelio.com/livres/exemple",
    "score": 8.21,
    "masque_moyenne": 8.5,
    "nb_critiques": 4,
}
SANS_SCORE = LIVRE | {"score": None, "masque_moyenne": None, "nb_critiques": None}


def reponse(*livres: dict[str, Any], **autres: Any) -> bytes:
    return json.dumps({"livres": livres, **autres}).encode()


def test_les_livres_de_la_reponse_sont_lus_avec_ou_sans_score() -> None:
    assert lire_reponse(reponse(LIVRE, SANS_SCORE)) == [LIVRE, SANS_SCORE]


def test_une_base_sans_livre_associe_est_une_reponse_valable() -> None:
    assert lire_reponse(reponse()) == []


def test_un_lmelp_plus_recent_peut_ajouter_des_valeurs() -> None:
    assert lire_reponse(reponse(LIVRE | {"nouveau": 1}, version="9.9.9")) == [LIVRE]


@pytest.mark.parametrize(
    "brut",
    [
        pytest.param(b"<html>Connexion</html>", id="page de connexion"),
        pytest.param(b"", id="vide"),
        pytest.param(b"\xff\xfe", id="illisible"),
        pytest.param(b"[]", id="liste"),
        pytest.param(b'{"detail": "Not Found"}', id="sans livres"),
        pytest.param(b'{"livres": null}', id="livres nuls"),
        pytest.param(b'{"livres": ["a"]}', id="livre sans objet"),
        pytest.param(reponse({"calibre_id": 1}), id="livre incomplet"),
        pytest.param(reponse(LIVRE | {"calibre_id": "12"}), id="identifiant texte"),
        pytest.param(reponse(LIVRE | {"score": "8.21"}), id="score texte"),
    ],
)
def test_une_reponse_inattendue_est_refusee(brut: bytes) -> None:
    """Sinon elle remplacerait les dernières données reçues."""
    with pytest.raises(ReponseInvalideError):
        lire_reponse(brut)


def erreur_http(code: int) -> HTTPError:
    return HTTPError("https://lmelp.exemple.fr", code, "", None, None)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("erreur", "attendue"),
    [
        (URLError("Name or service not known"), INJOIGNABLE),
        (TimeoutError(), INJOIGNABLE),
        (ConnectionResetError(), INJOIGNABLE),
        # Le serveur web répond, mais lmelp est arrêté derrière lui
        (erreur_http(502), INJOIGNABLE),
        (erreur_http(504), INJOIGNABLE),
        (erreur_http(503), ERREUR),
        (erreur_http(500), ERREUR),
        (erreur_http(404), ERREUR),
        (ReponseInvalideError("ce n'est pas lmelp"), ERREUR),
    ],
)
def test_lmelp_injoignable_ou_en_erreur(erreur: Exception, attendue: str) -> None:
    assert panne(erreur) == attendue


RECUS = datetime(2027, 1, 2, 14, 5).timestamp()


@pytest.mark.parametrize(
    ("situation", "attendu"),
    [
        ({}, "Aucun score reçu"),
        ({"recus_le": RECUS}, "Scores du 2 janvier 2027 à 14:05"),
        (
            {"recus_le": datetime(2026, 8, 1, 9, 30).timestamp()},
            "Scores du 1er août 2026 à 09:30",
        ),
        ({"recus_le": RECUS, "en_cours": True}, "Actualisation en cours…"),
        (
            {"recus_le": RECUS, "panne": INJOIGNABLE},
            "lmelp injoignable, scores du 2 janvier 2027 à 14:05",
        ),
        (
            {"recus_le": RECUS, "panne": ERREUR},
            "Erreur de lmelp, scores du 2 janvier 2027 à 14:05",
        ),
        ({"panne": INJOIGNABLE}, "lmelp injoignable, aucun score reçu"),
        ({"adresse": ""}, "Adresse de lmelp à renseigner dans Réglages…"),
    ],
)
def test_le_menu_dit_ou_en_sont_les_scores(
    situation: dict[str, Any], attendu: str
) -> None:
    defaut = {
        "adresse": "https://lmelp.exemple.fr",
        "recus_le": None,
        "en_cours": False,
        "panne": None,
    }
    assert etat(**(defaut | situation)) == attendu
