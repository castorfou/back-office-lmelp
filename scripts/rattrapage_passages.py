#!/usr/bin/env python3
"""Rattrapage des Passages des émissions déjà repérées (Issue #502).

Recalcule les Passages de chaque émission qui a des Segments, pour que les
émissions repérées avant la Rectification en profitent. Chaque émission passe
par le recalcul habituel, `PassagesService.recalculer()`, avec ses
protections : un Passage corrigé, figé ou supprimé n'est ni déplacé ni recréé.

Geste manuel, à faire une seule fois, après lecture des chiffres de
`scripts/mesure_reperage_passages.py`. Sans `--ecrire`, le script liste
seulement les émissions qu'il recalculerait et n'écrit rien. Il finit par un
compte rendu (émissions traitées, erreurs) ; une erreur sur une émission
n'arrête pas les suivantes, et le code de sortie vaut 1 s'il y en a eu.

Usage :
    python scripts/rattrapage_passages.py                      # liste, MONGODB_URL
    python scripts/rattrapage_passages.py --mongo-url mongodb://hote:27018 --ecrire
    python scripts/rattrapage_passages.py --episode 678cce6fa414f229887780c3 --ecrire
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


# le code du dépôt de ce script, même si le venv pointe sur un autre checkout
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from back_office_lmelp.services.passages_service import (  # noqa: E402
    PassagesService,
)


BASE_PAR_DEFAUT = "masque_et_la_plume"


class Base:
    """Remplace `mongodb_service` pour le service des Passages."""

    def __init__(self, db: Any) -> None:
        self._db = db

    def get_collection(self, nom: str) -> Any:
        return self._db[nom]


@dataclass
class CompteRendu:
    traitees: list[str] = field(default_factory=list)
    erreurs: list[tuple[str, str]] = field(default_factory=list)


def emissions_a_rattraper(db: Any, episodes: Iterable[str] | None = None) -> list[str]:
    """Émissions qui ont des Segments."""
    filtre: dict[str, Any] = {"segments.0": {"$exists": True}}
    if episodes is not None:
        filtre["episode_oid"] = {"$in": list(episodes)}
    return sorted(db.episode_segments.distinct("episode_oid", filtre))


def rattraper(db: Any, episodes: Iterable[str] | None = None) -> CompteRendu:
    """Recalcule les Passages de chaque émission ; une erreur sur une émission
    est notée dans le compte rendu sans arrêter les suivantes."""
    service = PassagesService()
    base: Any = Base(db)
    service.mongodb_service = base
    compte_rendu = CompteRendu()
    for episode_oid in emissions_a_rattraper(db, episodes):
        try:
            service.recalculer(episode_oid)
        except Exception as exc:
            compte_rendu.erreurs.append((episode_oid, f"{type(exc).__name__}: {exc}"))
        else:
            compte_rendu.traitees.append(episode_oid)
    return compte_rendu


def afficher(compte_rendu: CompteRendu) -> str:
    lignes = [
        f"Émissions traitées : {len(compte_rendu.traitees)}",
        f"Erreurs : {len(compte_rendu.erreurs)}",
    ]
    lignes += [f"  {oid} : {message}" for oid, message in compte_rendu.erreurs]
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
        "--episode", action="append", help="episode_oid à recalculer (répétable)"
    )
    parser.add_argument(
        "--ecrire",
        action="store_true",
        help="recalcule pour de bon ; sans lui, liste les émissions et n'écrit rien",
    )
    args = parser.parse_args(argv)
    client: Any = MongoClient(args.mongo_url, serverSelectionTimeoutMS=10_000)
    try:
        db = client[args.base]
        if not args.ecrire:
            emissions = emissions_a_rattraper(db, args.episode)
            print(f"{len(emissions)} émission(s) à recalculer, rien n'est écrit :")
            print("\n".join(f"  {oid}" for oid in emissions))
            print("Relancer avec --ecrire pour recalculer leurs Passages.")
            return 0
        compte_rendu = rattraper(db, args.episode)
        print(afficher(compte_rendu))
        return 1 if compte_rendu.erreurs else 0
    finally:
        client.close()


if __name__ == "__main__":
    sys.exit(main())
