"""Témoins complets des Passages, extraits de la base de prod (Issue #498).

Un témoin complet (`temoin_2024-06-23.json`) garde, en JSON étendu MongoDB,
les documents réels de l'émission : épisode (sans sa transcription), résumé,
émission, entrées du cache livres-auteurs, livres, auteurs et Passages. Les
types sont ceux de la base : `episode_oid` et `livre_oid` en String,
`book_id`/`author_id`/`auteur_id` en ObjectId, dates en datetime.

`charger_temoin()` insère ces documents dans une base (mongomock) et rend
l'`episode_oid` de l'émission.
"""

from pathlib import Path
from typing import Any

from bson import json_util


DOSSIER = Path(__file__).parent / "passages"
TEMOIN_2024_06_23 = DOSSIER / "temoin_2024-06-23.json"


def lire_temoin(chemin: Path = TEMOIN_2024_06_23) -> dict[str, Any]:
    return dict(json_util.loads(chemin.read_text()))


def charger_temoin(db: Any, chemin: Path = TEMOIN_2024_06_23) -> str:
    temoin = lire_temoin(chemin)
    episode_oid = str(temoin["episode_oid"])
    db.episodes.insert_one(temoin["episode"])
    db.avis_critiques.insert_one(temoin["avis_critique"])
    if temoin.get("emission"):
        db.emissions.insert_one(temoin["emission"])
    db.episode_segments.insert_one(
        {
            "episode_oid": episode_oid,
            "segments": [
                {"debut_ms": debut, "fin_ms": fin, "texte": texte}
                for debut, fin, texte in temoin["segments"]
            ],
        }
    )
    for collection in ("livresauteurs_cache", "livres", "auteurs", "passages"):
        if temoin[collection]:
            db[collection].insert_many(temoin[collection])
    return episode_oid
