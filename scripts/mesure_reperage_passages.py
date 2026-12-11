#!/usr/bin/env python3
"""Mesure du repérage des Passages contre les Passages corrigés à la main
(Issue #498).

Pour chaque émission qui a des Segments et un résumé, le script rejoue le
repérage (`reperer_passages`) et compare chaque Passage repéré au Passage
corrigé à la main (`origine: "corrige"`) de la même citation. Il affiche, par
émission et au total : Passages trouvés, livres sans Passage, écart des bornes
repérées aux bornes corrigées.

Il n'écrit rien : la base n'est lue qu'à travers `BaseEnLectureSeule`, qui
n'expose que des lectures. Il se lance donc aussi bien contre la base locale
que contre la prod.

Variantes : chaque `Variante` prépare les Segments d'une émission avant le
repérage. La première de la liste sert de référence ; pour les suivantes, le
script compte les émissions améliorées et dégradées. « sans Rectification »
garde la transcription de whisper ; « avec Rectification » lit les Segments
rectifiés d'après les livres validés de l'émission. Une nouvelle piste
s'ajoute à `VARIANTES` en donnant sa fonction de préparation.

Usage :
    python scripts/mesure_reperage_passages.py                    # MONGODB_URL
    python scripts/mesure_reperage_passages.py --mongo-url mongodb://hote:27018
    python scripts/mesure_reperage_passages.py --episode 678cce6fa414f229887780c3
"""

from __future__ import annotations

import argparse
import os
import statistics
import sys
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from bson import ObjectId


# le code du dépôt de ce script, même si le venv pointe sur un autre checkout
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from back_office_lmelp.services.passages_service import (  # noqa: E402
    ORIGINE_CORRIGE,
    PassagesService,
)
from back_office_lmelp.utils.rectification import rectifier  # noqa: E402
from back_office_lmelp.utils.reperage_passages import (  # noqa: E402
    Segment,
    reperer_passages,
)


BASE_PAR_DEFAUT = "masque_et_la_plume"
BORNE_JUSTE_MS = 5_000  # une borne repérée à 5 s ou moins de la corrigée


# ------------------------------------------------------------ lecture seule
class EcritureInterditeError(RuntimeError):
    pass


class CollectionEnLectureSeule:
    """Une collection dont seules les lectures sont accessibles."""

    LECTURES = frozenset({"find", "find_one", "distinct", "count_documents"})

    def __init__(self, collection: Any) -> None:
        self._collection = collection

    def __getattr__(self, nom: str) -> Any:
        if nom not in self.LECTURES:
            raise EcritureInterditeError(
                f"{nom}() refusé : la mesure ne fait que lire la base"
            )
        return getattr(self._collection, nom)


class BaseEnLectureSeule:
    """Remplace `mongodb_service` pour le service des Passages."""

    def __init__(self, db: Any) -> None:
        self._db = db

    def get_collection(self, nom: str) -> CollectionEnLectureSeule:
        return CollectionEnLectureSeule(self._db[nom])


# ---------------------------------------------------------------- variantes
# (service des Passages en lecture seule, episode_oid, Segments) → Segments
PreparationDesSegments = Callable[[PassagesService, str, list[Segment]], list[Segment]]


@dataclass(frozen=True)
class Variante:
    nom: str
    preparer: PreparationDesSegments


def _segments_tels_quels(
    service: PassagesService, episode_oid: str, segments: list[Segment]
) -> list[Segment]:
    return segments


def _segments_rectifies(
    service: PassagesService, episode_oid: str, segments: list[Segment]
) -> list[Segment]:
    """Les Segments rectifiés d'après les livres validés de l'émission."""
    return rectifier(segments, service.paires_de_rectification(episode_oid)).segments


SANS_RECTIFICATION = Variante("sans Rectification", _segments_tels_quels)
AVEC_RECTIFICATION = Variante("avec Rectification", _segments_rectifies)
VARIANTES: list[Variante] = [SANS_RECTIFICATION, AVEC_RECTIFICATION]


# ------------------------------------------------------------------ mesures
@dataclass(frozen=True)
class BorneComparee:
    """Un Passage corrigé à la main et le Passage repéré de la même citation."""

    titre: str
    corrige_debut_ms: int
    corrige_fin_ms: int
    repere_debut_ms: int | None = None
    repere_fin_ms: int | None = None

    @property
    def ecart_debut_ms(self) -> int | None:
        if self.repere_debut_ms is None:
            return None
        return self.repere_debut_ms - self.corrige_debut_ms

    @property
    def ecart_fin_ms(self) -> int | None:
        if self.repere_fin_ms is None:
            return None
        return self.repere_fin_ms - self.corrige_fin_ms


@dataclass
class MesureVariante:
    livres: int = 0  # citations du résumé
    trouves: int = 0  # citations qui ont un Passage repéré
    sans_passage: list[str] = field(default_factory=list)
    bornes: list[BorneComparee] = field(default_factory=list)

    @property
    def non_reperes(self) -> int:
        """Passages corrigés dont la citation n'a pas de Passage repéré."""
        return sum(1 for b in self.bornes if b.repere_debut_ms is None)

    def score(self) -> tuple[int, int, int]:
        """Plus petit = meilleur : livres sans Passage, corrigés non repérés,
        somme des écarts de bornes."""
        ecarts = sum(
            abs(b.ecart_debut_ms or 0) + abs(b.ecart_fin_ms or 0) for b in self.bornes
        )
        return (len(self.sans_passage), self.non_reperes, ecarts)


@dataclass
class MesureEmission:
    episode_oid: str
    titre: str = ""
    date: str = ""
    par_variante: dict[str, MesureVariante] = field(default_factory=dict)


def _emissions_a_mesurer(db: Any, episodes: Iterable[str] | None) -> list[str]:
    """Émissions qui ont des Segments et un résumé."""
    filtre: dict[str, Any] = {"segments.0": {"$exists": True}}
    if episodes is not None:
        filtre["episode_oid"] = {"$in": list(episodes)}
    avec_segments = set(db.episode_segments.distinct("episode_oid", filtre))
    avec_resume = set(
        db.avis_critiques.distinct(
            "episode_oid",
            {
                "episode_oid": {"$in": list(avec_segments)},
                "summary": {"$nin": [None, ""]},
            },
        )
    )
    return sorted(avec_segments & avec_resume)


def mesurer_emission(
    service: PassagesService, episode_oid: str, variantes: list[Variante]
) -> dict[str, MesureVariante]:
    segments = [
        Segment(s["debut_ms"], s["fin_ms"], s["texte"])
        for s in service.segments_de(episode_oid)
    ]
    lignes = service._livres_du_resume(episode_oid)
    noms = service._noms_des_livres(episode_oid, lignes)
    citations = service._citations(episode_oid, noms, lignes)
    citation_de = {livre: citation for citation, livre in citations.items()}
    corriges = [
        p
        for p in service.mongodb_service.get_collection("passages").find(
            {"episode_oid": episode_oid, "origine": ORIGINE_CORRIGE}
        )
        if not p.get("supprime")
    ]

    resultats: dict[str, MesureVariante] = {}
    for variante in variantes:
        reperage = reperer_passages(
            variante.preparer(service, episode_oid, list(segments)), lignes
        )
        # comme recalculer() : une citation est retrouvée par l'id de son
        # livre ou par son titre brut
        reperes: dict[tuple[str, str], Any] = {}
        for repere in reperage.passages:
            citation = citation_de.get(repere.livre)
            if citation is None:  # ligne du même critique : une seule citation
                continue
            reperes.setdefault(citation, repere)
            reperes.setdefault(
                (service._cle(repere.livre.titre, None, {}), citation[1]), repere
            )
        resultat = MesureVariante(livres=len(citations))
        for citation, livre in citations.items():
            if citation in reperes:
                resultat.trouves += 1
            else:
                resultat.sans_passage.append(livre.titre)
        for corrige in sorted(corriges, key=lambda p: p["debut_ms"]):
            cle, critique = service._cle_citation(corrige, noms)
            repere = reperes.get((cle, critique)) or reperes.get(
                (service._cle(corrige["titre"], None, {}), critique)
            )
            resultat.bornes.append(
                BorneComparee(
                    titre=corrige["titre"],
                    corrige_debut_ms=corrige["debut_ms"],
                    corrige_fin_ms=corrige["fin_ms"],
                    repere_debut_ms=repere.debut_ms if repere else None,
                    repere_fin_ms=repere.fin_ms if repere else None,
                )
            )
        resultats[variante.nom] = resultat
    return resultats


def mesurer(
    db: Any,
    variantes: list[Variante] | None = None,
    episodes: Iterable[str] | None = None,
) -> list[MesureEmission]:
    """Mesure le repérage de chaque émission, pour chaque variante. Ne lit la
    base qu'en lecture seule."""
    variantes = variantes or VARIANTES
    service = PassagesService()
    lecture: Any = BaseEnLectureSeule(db)
    service.mongodb_service = lecture
    mesures = []
    for episode_oid in _emissions_a_mesurer(lecture._db, episodes):
        mesure = MesureEmission(
            episode_oid, par_variante=mesurer_emission(service, episode_oid, variantes)
        )
        episode = lecture.get_collection("episodes").find_one(
            {"_id": ObjectId(episode_oid)}, {"titre": 1, "date": 1}
        )
        if episode:
            mesure.titre = episode.get("titre") or ""
            date = episode.get("date")
            mesure.date = date.strftime("%Y-%m-%d") if date else ""
        mesures.append(mesure)
    return mesures


# --------------------------------------------------------------- affichage
@dataclass
class Bilan:
    emissions: int = 0
    livres: int = 0
    trouves: int = 0
    sans_passage: int = 0
    corriges: int = 0
    non_reperes: int = 0
    ecarts_debut: list[int] = field(default_factory=list)
    ecarts_fin: list[int] = field(default_factory=list)
    ameliorees: list[str] = field(default_factory=list)
    degradees: list[str] = field(default_factory=list)


def bilan(mesures: list[MesureEmission], variante: str, reference: str) -> Bilan:
    total = Bilan()
    for mesure in mesures:
        resultat = mesure.par_variante[variante]
        total.emissions += 1
        total.livres += resultat.livres
        total.trouves += resultat.trouves
        total.sans_passage += len(resultat.sans_passage)
        total.corriges += len(resultat.bornes)
        total.non_reperes += resultat.non_reperes
        for borne in resultat.bornes:
            if borne.ecart_debut_ms is not None and borne.ecart_fin_ms is not None:
                total.ecarts_debut.append(abs(borne.ecart_debut_ms))
                total.ecarts_fin.append(abs(borne.ecart_fin_ms))
        if variante != reference:
            score = resultat.score()
            score_reference = mesure.par_variante[reference].score()
            if score < score_reference:
                total.ameliorees.append(mesure.episode_oid)
            elif score > score_reference:
                total.degradees.append(mesure.episode_oid)
    return total


def _s(ms: int | float | None) -> str:
    return "—" if ms is None else f"{ms / 1000:.1f} s"


def _ecart(ms: int | None) -> str:
    return "non repéré" if ms is None else f"{ms / 1000:+.1f} s"


def afficher(mesures: list[MesureEmission], variantes: list[Variante]) -> str:
    lignes: list[str] = []
    reference = variantes[0].nom
    for mesure in mesures:
        lignes.append(f"\n{mesure.date} {mesure.episode_oid} {mesure.titre[:60]}")
        for variante in variantes:
            r = mesure.par_variante[variante.nom]
            lignes.append(
                f"  [{variante.nom}] trouvés {r.trouves}/{r.livres}, "
                f"sans Passage {len(r.sans_passage)}"
                + (f" ({', '.join(r.sans_passage)})" if r.sans_passage else "")
            )
            for b in r.bornes:
                lignes.append(
                    f"    corrigé {b.titre[:45]!r} : début {_ecart(b.ecart_debut_ms)}"
                    f", fin {_ecart(b.ecart_fin_ms)}"
                )
    lignes.append("\n=== Total ===")
    for variante in variantes:
        t = bilan(mesures, variante.nom, reference)
        justes = sum(1 for e in t.ecarts_debut if e <= BORNE_JUSTE_MS)
        lignes += [
            f"[{variante.nom}]",
            f"  émissions mesurées        : {t.emissions}",
            f"  Passages trouvés          : {t.trouves}/{t.livres}",
            f"  livres sans Passage       : {t.sans_passage}",
            f"  Passages corrigés         : {t.corriges}"
            f" (dont non repérés : {t.non_reperes})",
            f"  écart début médian / moyen: "
            f"{_s(statistics.median(t.ecarts_debut) if t.ecarts_debut else None)}"
            f" / {_s(statistics.mean(t.ecarts_debut) if t.ecarts_debut else None)}",
            f"  écart fin médian / moyen  : "
            f"{_s(statistics.median(t.ecarts_fin) if t.ecarts_fin else None)}"
            f" / {_s(statistics.mean(t.ecarts_fin) if t.ecarts_fin else None)}",
            f"  débuts à ≤ {BORNE_JUSTE_MS // 1000} s du corrigé  : "
            f"{justes}/{len(t.ecarts_debut)}",
        ]
        if variante.nom != reference:
            lignes += [
                f"  émissions améliorées      : {len(t.ameliorees)}",
                f"  émissions dégradées       : {len(t.degradees)}"
                + (f" ({', '.join(t.degradees)})" if t.degradees else ""),
            ]
    return "\n".join(lignes)


def main(argv: list[str] | None = None) -> int:
    from pymongo import MongoClient

    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--mongo-url",
        default=os.getenv("MONGODB_URL", "mongodb://localhost:27017"),
        help="URL MongoDB (défaut : $MONGODB_URL, sinon la base locale)",
    )
    parser.add_argument("--base", default=BASE_PAR_DEFAUT)
    parser.add_argument(
        "--episode", action="append", help="episode_oid à mesurer (répétable)"
    )
    args = parser.parse_args(argv)
    client: Any = MongoClient(args.mongo_url, serverSelectionTimeoutMS=10_000)
    try:
        mesures = mesurer(client[args.base], VARIANTES, args.episode)
        print(afficher(mesures, VARIANTES))
    finally:
        client.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
