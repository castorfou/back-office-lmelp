"""Livres de la bibliothèque factice et leurs scores : tout est inventé.

Calibre numérote les livres dans l'ordre de cette liste, à partir de 1. Lu aussi par
preparation.py, donc par le Python de Calibre : bibliothèque standard seulement.
"""

from typing import Any


Livre = dict[str, Any]


def _livre(titre: str, score: float | None = None, critiques: int = 3, **autres: Any):
    return {"titre": titre, "score": score, "critiques": critiques} | autres


LIVRES: list[Livre] = [
    _livre("Le Phare immobile", 8.21, 4, url="https://babelio.exemple.fr/phare"),
    _livre("Trois hivers à Nulle-Part"),  # dans lmelp, mais sans score
    _livre("L'Été des brouillons", inconnu=True),  # absent de lmelp
    _livre("Déjà lu", 9.5, lu=True),
    _livre("Déjà lu par étiquette", 9.4, etiquettes=["roman", "lu"]),
    _livre("Déjà sur la liseuse", 9.3, etiquettes=["onkindle"]),
    _livre("Un seul critique enthousiaste", 9.0, 1),
    _livre("Un seul critique déçu", 2.0, 1),
    _livre("Commencé puis reposé", 8.1, 2, lu=False),
    *(_livre(f"Récit {n:02}", 8 - n / 10) for n in range(1, 25)),
]
PHARE, UN_SEUL, UN_SEUL_DECU, REPOSE, RECIT_1 = 1, 7, 8, 9, 10
# Les livres à lire notés par plusieurs critiques : le phare, le reposé, les récits
A_LIRE = 26
RECOMMANDES = [PHARE, REPOSE, *range(RECIT_1, RECIT_1 + 18)]


def reponse_de_lmelp() -> list[Livre]:
    return [
        {
            "calibre_id": calibre_id,
            "livre_id": f"65f0c0ffee00000000{calibre_id:06}",
            "url_babelio": livre.get("url"),
            "score": livre["score"],
            "masque_moyenne": livre["score"] and 8.5,
            "nb_critiques": livre["score"] and livre["critiques"],
        }
        for calibre_id, livre in enumerate(LIVRES, start=1)
        if not livre.get("inconnu")
    ]
