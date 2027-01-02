"""Vue « Mes recommandations » dans un vrai Calibre (Issue #562)."""

from faux_lmelp import LIVRES
from livres_inventes import (
    A_LIRE,
    PHARE,
    RECOMMANDES,
    REPOSE,
    UN_SEUL,
    UN_SEUL_DECU,
)


COLONNES = [
    "#lmelp_score",
    "#lmelp_masque",
    *("title", "authors", "series", "pubdate", "timestamp", "size", "tags"),
]
LISTE = f"20 recommandations sur {A_LIRE}"


def test_entrer_choisir_puis_tout_retrouver(calibre, lmelp) -> None:
    vu = calibre.lancer("vue")

    entree = vu["entree"]
    assert entree["livres"] == RECOMMANDES
    assert entree["colonnes"] == COLONNES
    assert entree["premiere_ligne"][:4] == [
        *("8.21", "8.5 (4)", "Le Phare immobile", "Anne Exemple"),
    ]
    assert entree["bandeau"].startswith(f"{LISTE} · scores du ")
    assert entree["selection"] == [PHARE]
    assert entree["cochee"] is True
    assert entree["colonnes_enregistrees"] is False

    avec = vu["un_seul_critique"]
    assert avec["livres"] == [UN_SEUL, *RECOMMANDES, UN_SEUL_DECU]
    assert avec["bandeau"].startswith(f"{LISTE} + 2 avec un seul critique · ")
    assert avec["selection"] == [PHARE]
    assert vu["decochee"] == entree

    repose = next(x for x in LIVRES if x["calibre_id"] == REPOSE)
    assert vu["pages"] == [f"{lmelp.adresse}/livre/{repose['livre_id']}"]

    assert vu["avant"]["marques"] == {"2": "à moi"}
    assert vu["avant"]["selection"] == [14]
    assert vu["apres"] == vu["avant"]
    assert vu["dates_apres"] == vu["dates_avant"]


def test_une_recherche_fait_quitter_la_vue(calibre) -> None:
    vu = calibre.lancer("recherches")
    avant = vu["avant"]

    assert avant["surlignage"] is True
    assert vu["surlignage"]["livres"] == RECOMMANDES
    apres = vu["recherche"]
    assert apres["recherche"] == "title:phare"
    assert len(apres["livres"]) == len(avant["livres"])  # surlignage rendu
    for rendu in ("colonnes", "largeurs", "tri", "marques", "surlignage"):
        assert apres[rendu] == avant[rendu]
    assert apres["bandeau"] is None
    assert apres["cochee"] is False
    assert apres["colonnes_enregistrees"] is True

    # Calibre efface la recherche en changeant de bibliothèque virtuelle
    virtuelle = vu["bibliotheque_virtuelle"]
    assert sorted(virtuelle["livres"]) == list(range(1, 12))
    assert virtuelle["colonnes"] == avant["colonnes"]
    assert virtuelle["bandeau"] is None
    # Sauf si l'utilisateur a réglé Calibre pour la garder
    courte = vu["dans_la_courte"]
    assert courte["livres"] == RECOMMANDES[:4]
    assert courte["bandeau"].startswith("4 recommandations sur 4 · ")
    vide = vu["dans_la_vide"]
    assert vide["livres"] == []
    assert vide["bandeau"].startswith(
        "Aucune recommandation dans cette bibliothèque virtuelle · "
    )
    assert vu["dans_toute_la_bibliotheque"]["livres"] == RECOMMANDES

    assert vu["grisee"] is True
    assert vu["liseuse"]["bandeau"] is None
    assert vu["retour"]["bandeau"].startswith(LISTE)
    assert vu["retour"]["livres"] == RECOMMANDES


def test_changer_de_bibliotheque_rend_ses_colonnes(calibre) -> None:
    vu = calibre.lancer("autre_bibliotheque")

    assert vu["autre"]["livres"] == []
    assert vu["autre"]["bandeau"] is None
    assert vu["autre"]["cochee"] is False
    # Rien de la première bibliothèque ne passe dans la seconde
    assert vu["autre"]["marques"] == {}
    assert vu["autre"]["largeurs"]["title"] != 123
    for rendu in ("colonnes", "largeurs", "recherche", "bandeau"):
        assert vu["apres"][rendu] == vu["avant"][rendu]
    assert sorted(vu["apres"]["livres"]) == sorted(vu["avant"]["livres"])


def test_le_premier_calcul_remplit_la_vue_tout_seul(calibre, lmelp) -> None:
    lmelp.attente = 2

    vu = calibre.lancer("actualisation")

    assert vu["premier_calcul"]["livres"] == []
    assert vu["premier_calcul"]["bandeau"] == "Calcul des scores par lmelp…"
    assert vu["premier_calcul"]["colonnes"] == COLONNES
    assert vu["rempli"]["livres"] == RECOMMANDES
    assert vu["rempli"]["bandeau"].startswith(f"{LISTE} · scores du ")

    # Les scores restent pendant l'actualisation ; rien ne bouge sous la souris
    assert vu["pendant"]["livres"] == RECOMMANDES
    assert vu["pendant"]["bandeau"].endswith(" · actualisation en cours…")
    assert vu["bouton_actif"] is False
    assert vu["apres"]["livres"] == RECOMMANDES
    assert vu["apres"]["selection"] == [12]
    assert vu["apres"]["recherche"] == "recherche en train d'être tapée"


def test_une_panne_garde_la_liste_et_sa_date(calibre, lmelp) -> None:
    lmelp.codes = [200, None]
    lmelp.attente = 1

    vu = calibre.lancer("actualisation")

    date = vu["rempli"]["bandeau"].removeprefix(f"{LISTE} · ")
    assert vu["apres"]["bandeau"] == f"{LISTE} · lmelp injoignable, {date}"
    assert vu["apres"]["livres"] == RECOMMANDES


def test_fermer_calibre_pendant_la_vue_garde_les_colonnes(calibre) -> None:
    avant = calibre.lancer("ferme_dans_la_vue")
    apres = calibre.lancer("au_demarrage")["liste"]

    assert avant["entree"]["colonnes"] == COLONNES
    for rendu in ("livres", "colonnes", "largeurs", "marques", "recherche"):
        assert apres[rendu] == avant["avant"][rendu]
    assert apres["tri"][:2] == avant["avant"]["tri"][:2]


def test_la_premiere_utilisation_cree_les_colonnes_apres_accord(calibre) -> None:
    vu = calibre.lancer("premiere_utilisation", avec_colonnes=False)

    assert vu["refus"] == ["question"]
    assert vu["colonnes_apres_refus"] == []
    assert vu["accord"] == ["question", "redemarrage propose"]
    # Redémarrage refusé : il est reproposé, sans recréer les colonnes
    assert vu["deuxieme_clic"] == ["redemarrage propose"]
    assert vu["redemarrage"] == ["redemarrage propose", {"restart": True}]
    assert vu["apres"] == vu["avant"]
    assert vu["dates_apres"] == vu["dates_avant"]

    redemarre = calibre.lancer("afficher_une_colonne")
    assert redemarre["liste"]["colonnes"] == vu["avant"]["colonnes"]
    assert redemarre["vue"]["livres"] == RECOMMANDES
    assert redemarre["vue"]["colonnes"] == COLONNES

    # Masquées une seule fois : l'utilisateur peut les afficher
    assert "#lmelp_score" in calibre.lancer("au_demarrage")["liste"]["colonnes"]
