"""Rectification des Segments d'une émission (Issue #495).

Une Rectification montre et fait chercher un mot de la transcription sous
l'orthographe du livre validé, là où whisper l'avait mal entendu (« Godet »
rectifié en « Gaudé », voir `CONTEXT.md`). Fonction pure : ni lecture ni
écriture MongoDB, comme le repérage.

Chaque `Paire` de l'émission relie l'écriture du résumé (celle de whisper,
reprise par le LLM) à la bonne écriture, celle du livre ou de l'auteur en
base. Les deux sont alignées mot à mot ; chaque mot qui diffère donne une
règle « mot de whisper → mot rectifié ».

- Auteur : le mot est rectifié partout dans l'émission où il apparaît comme
  mot entier, s'il ressemble au bon mot (à l'écrit ou à l'oreille) : un
  autre auteur retenu à la validation n'est pas une faute de whisper.
- Titre : mêmes règles, mais le mot n'est rectifié que là où un autre mot
  du même titre le côtoie dans le Segment (à `VOISINAGE` mots au plus) :
  « Peau d'ours » validé en « Peau d'ourse » ne réécrit pas chaque « ours »
  de l'émission. Un mot vide (article, déterminant, préposition : « des »,
  « tes », « sur ») n'est jamais rectifié dans un titre.

Seuls les mots substitués comptent : un mot inséré dans la bonne écriture
(« long » dans « Terrasses ou Notre long baiser… ») n'est jamais ajouté, un
mot retiré jamais supprimé.

Un mot est une suite de lettres ou de chiffres : une apostrophe ou un tiret
coupe (« l'œuvre » → l, œuvre), comme le découpage des Mots repères côté
frontend. La comparaison se fait sur le texte normalisé
(`normalize_for_matching`) : une différence de casse ou d'accent seule ne
produit rien. Le remplacement ne touche que le mot : la ponctuation autour
est gardée, aucun mot n'est ajouté ni retiré.
"""

import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from enum import Enum

from rapidfuzz import fuzz

from .reperage_passages import MOTS_VIDES, Segment, phonetique
from .text_utils import normalize_for_matching


class Nature(Enum):
    """Ce que la paire écrit : un nom d'auteur ou un titre."""

    AUTEUR = "auteur"
    TITRE = "titre"


@dataclass(frozen=True)
class Paire:
    """L'écriture du résumé (`origine`) et la bonne écriture (`bonne`)."""

    nature: Nature
    origine: str
    bonne: str


@dataclass(frozen=True)
class Rectification:
    """Un mot rectifié : le Segment (index), la position du mot dans le texte
    rectifié (en caractères), le mot de whisper et le mot rectifié."""

    segment: int
    position: int
    whisper: str
    rectifie: str


@dataclass(frozen=True)
class SegmentsRectifies:
    segments: list[Segment]
    rectifications: list[Rectification] = field(default_factory=list)


MOT = re.compile(r"[^\W_]+")
# un mot plus court n'est jamais rectifié : « de » → « du » réécrirait l'émission
LONGUEUR_MIN = 3
# ressemblance minimale (écrit ou prononciation) entre le mot de whisper et le bon
SEUIL_FAUTE = 50
# distance maximale (en mots) entre un mot de titre et un autre mot du titre
VOISINAGE = 2
# un mot vide de titre n'est jamais rectifié, ni ne rectifie : « des » validé en
# « les » est un article lu de travers, pas un mot mal entendu. Ceux du repérage,
# plus les Mots vides des Mots repères (frontend, `motsReperes.js`).
_PETITS_MOTS = (
    "les des aux une son ses mon mes ton tes ces cet cette dans sur sous pour "
    "par avec sans chez vers entre contre est sont qui que quoi dont mais ou "
    "donc car ni pas plus moins tout tous toute toutes elle elles ils nous vous "
    "leur leurs notre nos votre vos"
)
MOTS_VIDES_DE_TITRE = MOTS_VIDES | {
    normalize_for_matching(mot) for mot in _PETITS_MOTS.split()
}


@dataclass(frozen=True)
class _Regle:
    """Le mot rectifié et sa nature. Un mot d'auteur est rectifié partout ;
    un mot de titre seulement si l'un des autres mots (normalisés) de ses
    titres, `titres`, le côtoie."""

    bon: str
    nature: Nature
    titres: frozenset[str] = frozenset()


def _mots(texte: str) -> list[str]:
    return MOT.findall(texte)


def _cle(mot: str) -> str:
    return normalize_for_matching(mot)


def _substitutions(origine: str, bonne: str) -> list[tuple[str, str]]:
    """Mots de l'origine remplacés un à un par ceux de la bonne écriture
    (alignement mot à mot), sans insertion ni suppression."""
    mots_origine, mots_bons = _mots(origine), _mots(bonne)
    alignement = SequenceMatcher(
        a=[_cle(m) for m in mots_origine],
        b=[_cle(m) for m in mots_bons],
        autojunk=False,
    )
    substitutions: list[tuple[str, str]] = []
    for operation, i1, i2, j1, j2 in alignement.get_opcodes():
        if operation == "replace" and i2 - i1 == j2 - j1:
            substitutions += zip(mots_origine[i1:i2], mots_bons[j1:j2], strict=True)
    return substitutions


def _mal_ecrit(whisper: str, bon: str) -> bool:
    """Le mot de whisper est-il le bon mot mal écrit, et non un autre nom ?

    La validation retient parfois un autre auteur (« Henri Matisse » validé
    en « Pierre Courthion ») : ce n'est pas une faute de transcription. Sur
    la prod, les vraies fautes ressemblent au bon mot à l'écrit ou à l'oreille
    (« Godet »/« Gaudé » 60, « Cinetti »/« Sinety » 100 à l'oreille), les
    autres noms jamais au-delà de 36.
    """
    return (
        max(
            fuzz.ratio(whisper, bon),
            fuzz.ratio(phonetique(whisper), phonetique(bon)),
        )
        >= SEUIL_FAUTE
    )


def _regles(paires: list[Paire]) -> dict[str, _Regle]:
    """Mot de whisper (normalisé) → sa règle. Un mot que deux paires
    rectifient différemment est ambigu : il n'est pas rectifié. Un mot
    d'auteur rectifié partout l'emporte sur le même mot de titre."""
    bons: dict[str, str] = {}
    natures: dict[str, Nature] = {}
    titres: dict[str, frozenset[str]] = {}
    ambigus: set[str] = set()
    for paire in paires:
        mots_du_titre = frozenset(
            _cle(m) for m in _mots(paire.origine) + _mots(paire.bonne)
        )
        for whisper, bon in _substitutions(paire.origine, paire.bonne):
            cle = _cle(whisper)
            if len(cle) < LONGUEUR_MIN or len(_cle(bon)) < LONGUEUR_MIN:
                continue
            if not _mal_ecrit(cle, _cle(bon)):
                continue
            if paire.nature is Nature.TITRE and {cle, _cle(bon)} & MOTS_VIDES_DE_TITRE:
                continue
            if bons.get(cle, bon) != bon:
                ambigus.add(cle)
            bons[cle] = bon
            if paire.nature is Nature.AUTEUR:
                natures[cle] = Nature.AUTEUR
            else:
                natures.setdefault(cle, Nature.TITRE)
                titres[cle] = titres.get(cle, frozenset()) | (
                    mots_du_titre - {cle, _cle(bon)}
                )
    return {
        cle: _Regle(bon, natures[cle], titres.get(cle, frozenset()))
        for cle, bon in bons.items()
        if cle not in ambigus
    }


def _voisin_du_titre(cles: list[str], i: int, titres: frozenset[str]) -> bool:
    """Un autre mot du titre est-il à `VOISINAGE` mots au plus du mot `i` ?
    Un mot trop court (« d », « ou ») ne compte pas : « tueur d'ours » ne
    rappelle pas « Peau d'ours »."""
    voisins = cles[max(0, i - VOISINAGE) : i] + cles[i + 1 : i + 1 + VOISINAGE]
    return any(len(c) >= LONGUEUR_MIN and c in titres for c in voisins)


def rectifier(segments: list[Segment], paires: list[Paire]) -> SegmentsRectifies:
    """Les Segments rectifiés de l'émission et la liste des Rectifications."""
    regles = _regles(paires)
    if not regles:
        return SegmentsRectifies(list(segments))
    rectifies = []
    rectifications = []
    for index, segment in enumerate(segments):
        morceaux = []
        fin = 0
        longueur = 0  # du texte rectifié déjà écrit
        mots = list(MOT.finditer(segment.texte))
        cles = [_cle(mot.group()) for mot in mots]
        for i, mot in enumerate(mots):
            regle = regles.get(cles[i])
            if regle is None:
                continue
            if regle.nature is Nature.TITRE and not _voisin_du_titre(
                cles, i, regle.titres
            ):
                continue
            bon = regle.bon
            avant = segment.texte[fin : mot.start()]
            morceaux += [avant, bon]
            longueur += len(avant)
            rectifications.append(Rectification(index, longueur, mot.group(), bon))
            longueur += len(bon)
            fin = mot.end()
        if not morceaux:
            rectifies.append(segment)
            continue
        morceaux.append(segment.texte[fin:])
        rectifies.append(Segment(segment.debut_ms, segment.fin_ms, "".join(morceaux)))
    return SegmentsRectifies(rectifies, rectifications)
