"""Vue « Mes recommandations » : quels livres montrer, et que dire au-dessus."""

from collections.abc import Iterable, Mapping
from typing import NamedTuple

from .donnees import etat


NB_PROPOSES = 20
ETIQUETTES_EXCLUES = {"lu", "onkindle"}


class Choix(NamedTuple):
    livres: list[dict]  # dans l'ordre de la vue
    total: int  # livres à lire notés par plusieurs critiques, avant la limite
    ajoutes: int  # livres notés par un seul critique, en plus des premiers


def choisir(
    livres: list[dict],
    etats: Mapping[int, tuple[bool | None, Iterable[str]]],
    un_seul_critique: bool,
) -> Choix:
    """`etats` : colonne Read et étiquettes de chaque livre que Calibre peut montrer."""
    candidats = sorted(
        (
            livre
            for livre in livres
            if livre["score"] is not None
            and livre["calibre_id"] in etats
            and _a_lire(*etats[livre["calibre_id"]])
        ),
        key=lambda livre: (-livre["score"], livre["calibre_id"]),
    )
    plusieurs = [livre for livre in candidats if (livre["nb_critiques"] or 0) >= 2]
    seuls = [livre for livre in candidats if livre["nb_critiques"] == 1]
    ajoutes = seuls if un_seul_critique else []
    return Choix(plusieurs[:NB_PROPOSES] + ajoutes, len(plusieurs), len(ajoutes))


def _a_lire(lu: bool | None, etiquettes: Iterable[str]) -> bool:
    # Calibre ne distingue pas les majuscules dans les étiquettes
    return not lu and ETIQUETTES_EXCLUES.isdisjoint(e.lower() for e in etiquettes)


def marque(livre: dict) -> str:
    """Lue par les deux colonnes de la vue (adaptateur/colonnes.py)."""
    return f"{livre['score']:.2f}|{livre['masque_moyenne']}|{livre['nb_critiques']}"


def bandeau(
    adresse: str,
    recus_le: float | None,
    en_cours: bool,
    panne: str | None,
    proposes: int,
    total: int,
    ajoutes: int,
) -> str:
    """Texte au-dessus de la liste. `proposes` : sans compter les `ajoutes`."""
    if recus_le is None and en_cours:
        return "Calcul des scores par lmelp…"
    scores = etat(adresse, recus_le, en_cours=False, panne=panne)
    if recus_le is None:
        return scores
    if proposes:
        s = "s" if proposes > 1 else ""
        liste = f"{proposes} recommandation{s} sur {total}"
    else:
        liste = "Aucune recommandation"
    if ajoutes:
        liste += f" + {ajoutes} avec un seul critique"
    elif not proposes:
        liste += " dans cette bibliothèque virtuelle"
    parties = [liste, scores[0].lower() + scores[1:]]
    if en_cours:
        parties.append("actualisation en cours…")
    return " · ".join(parties)
