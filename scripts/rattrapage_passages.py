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
import sys
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


# le dépôt de ce script, pour le module partagé des scripts des Passages ;
# importé en premier, il met le code du dépôt (src/) sur le chemin d'import
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# isort: off
from scripts.passages_en_base import (  # noqa: E402
    Base,
    ajouter_options_de_base,
    base_ouverte,
    emissions_avec_segments,
)

# isort: on
from back_office_lmelp.services.passages_service import (  # noqa: E402
    PassagesService,
)


@dataclass
class CompteRendu:
    traitees: list[str] = field(default_factory=list)
    erreurs: list[tuple[str, str]] = field(default_factory=list)


def emissions_a_rattraper(db: Any, episodes: Iterable[str] | None = None) -> list[str]:
    """Émissions qui ont des Segments."""
    return sorted(emissions_avec_segments(db, episodes))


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
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ajouter_options_de_base(parser, "episode_oid à recalculer (répétable)")
    parser.add_argument(
        "--ecrire",
        action="store_true",
        help="recalcule pour de bon ; sans lui, liste les émissions et n'écrit rien",
    )
    args = parser.parse_args(argv)
    with base_ouverte(args) as db:
        if not args.ecrire:
            emissions = emissions_a_rattraper(db, args.episode)
            print(f"{len(emissions)} émission(s) à recalculer, rien n'est écrit :")
            print("\n".join(f"  {oid}" for oid in emissions))
            print("Relancer avec --ecrire pour recalculer leurs Passages.")
            return 0
        compte_rendu = rattraper(db, args.episode)
        print(afficher(compte_rendu))
        return 1 if compte_rendu.erreurs else 0


if __name__ == "__main__":
    sys.exit(main())
