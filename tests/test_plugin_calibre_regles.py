"""Règles du plugin Calibre : sans Calibre ni Qt (Issues #559, #561, #562)."""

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
from regles.recommandations import bandeau, choisir, marque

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


def livre(calibre_id: int, score: float | None, nb_critiques: int = 3) -> dict:
    return LIVRE | {
        "calibre_id": calibre_id,
        "score": score,
        "nb_critiques": nb_critiques,
    }


# État d'un livre dans Calibre : (colonne Read, étiquettes)
PAS_LU = (None, ())


def choix(livres: list[dict], un_seul_critique: bool = False, **calibre: Any) -> Any:
    etats = {x["calibre_id"]: PAS_LU for x in livres}
    etats.update({int(i.removeprefix("livre_")): e for i, e in calibre.items()})
    return choisir(livres, etats, un_seul_critique)


def ids(livres: list[dict]) -> list[int]:
    return [x["calibre_id"] for x in livres]


def test_les_20_meilleurs_livres_sont_proposes_par_score() -> None:
    resultat = choix([livre(i, i / 10) for i in range(1, 28)])

    assert ids(resultat.livres) == list(range(27, 7, -1))
    assert resultat.total == 27
    assert resultat.ajoutes == 0


@pytest.mark.parametrize(
    ("etat_calibre", "propose"),
    [
        ((None, ()), True),
        ((False, ("roman", "lu en partie")), True),
        ((True, ()), False),
        ((None, ("roman", "lu")), False),
        ((None, ("Lu",)), False),
        ((False, ("onkindle",)), False),
        ((None, ("OnKindle",)), False),
    ],
)
def test_un_livre_lu_ou_deja_sur_la_liseuse_n_est_pas_propose(
    etat_calibre: tuple, propose: bool
) -> None:
    resultat = choix([livre(1, 8.0), livre(2, 7.0)], livre_1=etat_calibre)

    assert ids(resultat.livres) == ([1, 2] if propose else [2])
    assert resultat.total == (2 if propose else 1)


def test_un_livre_sans_score_ou_hors_de_la_liste_de_calibre_est_ignore() -> None:
    resultat = choisir(
        [livre(1, None), livre(2, 8.0), livre(3, 7.0)], {3: PAS_LU}, True
    )

    assert ids(resultat.livres) == [3]


def test_un_seul_critique_ajoute_des_livres_sans_en_retirer() -> None:
    livres = [livre(i, i / 10) for i in range(1, 28)]
    livres += [livre(50, 9.9, 1), livre(51, 0.1, 1), livre(52, 9.0, 1)]

    sans = choix(livres, livre_52=(True, ()))
    avec = choix(livres, un_seul_critique=True, livre_52=(True, ()))

    assert set(ids(avec.livres)) == set(ids(sans.livres)) | {50, 51}
    assert (avec.total, avec.ajoutes) == (27, 2)


def test_la_marque_porte_le_score_la_moyenne_et_le_nombre() -> None:
    assert marque(LIVRE | {"score": 8.207}) == "8.21|8.5|4"


SCORES = "scores du 2 janvier 2027 à 14:05"
LISTE = "20 recommandations sur 27"


@pytest.mark.parametrize(
    ("situation", "attendu"),
    [
        ({}, f"{LISTE} · {SCORES}"),
        ({"ajoutes": 8}, f"{LISTE} + 8 avec un seul critique · {SCORES}"),
        ({"en_cours": True}, f"{LISTE} · {SCORES} · actualisation en cours…"),
        ({"panne": INJOIGNABLE}, f"{LISTE} · lmelp injoignable, {SCORES}"),
        ({"panne": ERREUR}, f"{LISTE} · erreur de lmelp, {SCORES}"),
        ({"proposes": 1, "total": 1}, f"1 recommandation sur 1 · {SCORES}"),
        (
            {"proposes": 0, "total": 0},
            f"Aucune recommandation dans cette bibliothèque virtuelle · {SCORES}",
        ),
        (
            {"proposes": 0, "total": 0, "ajoutes": 2},
            f"Aucune recommandation + 2 avec un seul critique · {SCORES}",
        ),
        ({"recus_le": None, "en_cours": True}, "Calcul des scores par lmelp…"),
        (
            {"recus_le": None, "panne": INJOIGNABLE},
            "lmelp injoignable, aucun score reçu",
        ),
        (
            {"recus_le": None, "adresse": ""},
            "Adresse de lmelp à renseigner dans Réglages…",
        ),
    ],
)
def test_le_bandeau_dit_ce_que_montre_la_vue(
    situation: dict[str, Any], attendu: str
) -> None:
    defaut: dict[str, Any] = {
        "adresse": "https://lmelp.exemple.fr",
        "recus_le": RECUS,
        "en_cours": False,
        "panne": None,
        "proposes": 20,
        "total": 27,
        "ajoutes": 0,
    }
    assert bandeau(**(defaut | situation)) == attendu
