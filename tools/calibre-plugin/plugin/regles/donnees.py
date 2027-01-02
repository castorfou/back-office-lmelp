"""Livres et scores reçus de lmelp : les lire, et dire où ils en sont."""

import json
from datetime import datetime
from urllib.error import HTTPError


INJOIGNABLE = "lmelp injoignable"
ERREUR = "Erreur de lmelp"
# Réponses du serveur web placé devant lmelp quand lmelp, lui, ne répond pas
CODES_LMELP_ARRETE = (502, 504)

NOMBRE = (int, float, type(None))
CHAMPS: dict[str, tuple[type, ...]] = {
    "calibre_id": (int,),
    "livre_id": (str,),
    "url_babelio": (str, type(None)),
    "score": NOMBRE,
    "masque_moyenne": NOMBRE,
    "nb_critiques": (int, type(None)),
}
MOIS = [
    "janvier",
    "février",
    "mars",
    "avril",
    "mai",
    "juin",
    "juillet",
    "août",
    "septembre",
    "octobre",
    "novembre",
    "décembre",
]


class ReponseInvalideError(ValueError):
    """Ce n'est pas la réponse attendue : elle ne doit rien remplacer."""


def lire_reponse(brut: bytes) -> list[dict]:
    """Livres de la réponse ; un champ inconnu est ignoré, un champ absent refusé."""
    try:
        reponse = json.loads(brut)
        livres = [{nom: livre[nom] for nom in CHAMPS} for livre in reponse["livres"]]
    except (ValueError, KeyError, TypeError) as e:
        raise ReponseInvalideError(f"Réponse inattendue : {e!r}") from e
    for livre in livres:
        for nom, types in CHAMPS.items():
            if not isinstance(livre[nom], types):
                raise ReponseInvalideError(f"{nom} inattendu : {livre[nom]!r}")
    return livres


def panne(erreur: Exception) -> str:
    """lmelp n'a pas répondu, ou il a répondu autre chose que les livres."""
    if isinstance(erreur, HTTPError):
        return INJOIGNABLE if erreur.code in CODES_LMELP_ARRETE else ERREUR
    return ERREUR if isinstance(erreur, ReponseInvalideError) else INJOIGNABLE


def etat(
    adresse: str, recus_le: float | None, en_cours: bool, panne: str | None
) -> str:
    """Ligne du menu. `recus_le` : heure de la dernière réponse réussie."""
    if not adresse:
        return "Adresse de lmelp à renseigner dans Réglages…"
    if en_cours:
        return "Actualisation en cours…"
    if recus_le is None:
        scores = "Aucun score reçu"
    else:
        date = datetime.fromtimestamp(recus_le)
        jour = "1er" if date.day == 1 else date.day
        scores = f"Scores du {jour} {MOIS[date.month - 1]} {date.year} à {date:%H:%M}"
    if panne:
        return f"{panne}, {scores[0].lower()}{scores[1:]}"
    return scores
