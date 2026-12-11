"""Ce que partagent les scripts des Passages lancés contre une base
(`mesure_reperage_passages.py`, `rattrapage_passages.py`) : le code du dépôt
sur le chemin d'import, les options de connexion, l'adaptateur qui remplace
`mongodb_service` et le choix des émissions qui ont des Segments.
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any


# le code du dépôt de ce script, même si le venv pointe sur un autre checkout
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

BASE_PAR_DEFAUT = "masque_et_la_plume"


def ajouter_options_de_base(parser: argparse.ArgumentParser, aide_episode: str) -> None:
    """`--mongo-url`, `--base` et `--episode` (répétable)."""
    parser.add_argument(
        "--mongo-url",
        default=os.getenv("MONGODB_URL", "mongodb://localhost:27017"),
        help="URL MongoDB (défaut : $MONGODB_URL, sinon la base locale)",
    )
    parser.add_argument("--base", default=BASE_PAR_DEFAUT)
    parser.add_argument("--episode", action="append", help=aide_episode)


@contextmanager
def base_ouverte(args: argparse.Namespace) -> Iterator[Any]:
    """La base des options, fermée en sortie."""
    from pymongo import MongoClient

    client: Any = MongoClient(args.mongo_url, serverSelectionTimeoutMS=10_000)
    try:
        yield client[args.base]
    finally:
        client.close()


class Base:
    """Remplace `mongodb_service` pour le service des Passages."""

    def __init__(self, db: Any) -> None:
        self._db = db

    def get_collection(self, nom: str) -> Any:
        return self._db[nom]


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


class BaseEnLectureSeule(Base):
    """Une `Base` dont les collections n'exposent que des lectures."""

    def get_collection(self, nom: str) -> CollectionEnLectureSeule:
        return CollectionEnLectureSeule(self._db[nom])


def emissions_avec_segments(db: Any, episodes: Iterable[str] | None = None) -> set[str]:
    """Émissions qui ont des Segments, parmi `episodes` s'il est donné."""
    filtre: dict[str, Any] = {"segments.0": {"$exists": True}}
    if episodes is not None:
        filtre["episode_oid"] = {"$in": list(episodes)}
    return set(db.episode_segments.distinct("episode_oid", filtre))
