"""
Réparation ponctuelle (Issue #447) : « Petite leçon d'astrologie… » de Marco Pesatori.

Babelio proposait la page d'un livre de Christophe Donner (« Emilio ou la petite
leçon de littérature »). Le livre a gardé cette URL, l'URL auteur lue sur la page a
été posée sur Marco Pesatori, puis la fusion par URL l'a absorbé dans Donner :
- le livre est rattaché à Christophe Donner et porte l'URL Babelio de Donner ;
- l'auteur Marco Pesatori n'existe plus ;
- l'entrée de cache pointe vers l'auteur supprimé et garde l'URL de Donner.

Actions :
1. Retrouver « Marco Pesatori » par son nom, ou le recréer (sans URL Babelio).
2. Livre : auteur_id → Pesatori ; retrait de url_babelio et des champs cover_mismatch_*.
3. Retirer le livre de la liste `livres` de Christophe Donner, l'ajouter à Pesatori.
4. Cache : author_id → Pesatori ; retrait de babelio_url / babelio_publisher.

Usage :
    python scripts/fix_issue_447_pesatori.py            # dry-run, n'écrit rien
    python scripts/fix_issue_447_pesatori.py --apply    # applique

Idempotent : relancé après coup, il ne trouve plus rien à corriger.
"""

import argparse
import os
from datetime import datetime
from typing import Any

from bson import ObjectId
from pymongo import MongoClient


MONGO_URI = os.getenv(
    "MONGODB_URL",
    os.getenv("MONGODB_URI", "mongodb://localhost:27018/masque_et_la_plume"),
)
DB_NAME = "masque_et_la_plume"

BOOK_ID = ObjectId("6b0c7ed5d68e758e20ad96c8")  # pragma: allowlist secret
DONNER_ID = ObjectId("692c8b9ce405566c2a0b86a3")  # pragma: allowlist secret
CACHE_ID = ObjectId("6b0c886f95e05f37a91383ee")  # pragma: allowlist secret
AUTHOR_NAME = "Marco Pesatori"
WRONG_URL_FRAGMENT = "Donner-Emilio-ou-la-petite-lecon-de-litterature"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument("--apply", action="store_true", help="écrire en base")
    apply = parser.parse_args().apply

    db = MongoClient(MONGO_URI)[DB_NAME]
    print(f"Base : {MONGO_URI.split('@')[-1]} — {'APPLY' if apply else 'DRY-RUN'}")

    livre = db.livres.find_one({"_id": BOOK_ID})
    cache = db.livresauteurs_cache.find_one({"_id": CACHE_ID})
    if not livre:
        print(f"ERREUR : livre {BOOK_ID} introuvable")
        return
    print(f"Livre : {livre['titre']!r}, auteur_id={livre.get('auteur_id')}")
    print(f"        url_babelio={livre.get('url_babelio')}")

    auteur = db.auteurs.find_one(
        {"nom": {"$regex": f"^{AUTHOR_NAME}$", "$options": "i"}}
    )
    now = datetime.now()
    if auteur:
        author_id = auteur["_id"]
        print(f"Auteur {AUTHOR_NAME} existant : {author_id}")
    else:
        author_id = ObjectId()
        print(f"Auteur {AUTHOR_NAME} absent : création {author_id}")
        if apply:
            db.auteurs.insert_one(
                {
                    "_id": author_id,
                    "nom": AUTHOR_NAME,
                    "livres": [],
                    "created_at": now,
                    "updated_at": now,
                }
            )

    book_set: dict[str, Any] = {"auteur_id": author_id, "updated_at": now}
    book_unset = {
        field: ""
        for field in (
            "url_babelio",
            "cover_mismatch_url_found",
            "cover_mismatch_page_title",
        )
        if field in livre
    }
    if livre.get("url_babelio") and WRONG_URL_FRAGMENT not in livre["url_babelio"]:
        print("URL Babelio du livre différente de l'URL fautive : conservée")
        book_unset.pop("url_babelio", None)
    print(f"Livre : $set auteur_id={author_id}, $unset {sorted(book_unset)}")

    print(f"Donner {DONNER_ID} : $pull livres {BOOK_ID}")
    print(f"{AUTHOR_NAME} {author_id} : $addToSet livres {BOOK_ID}")

    if cache:
        print(
            f"Cache {CACHE_ID} : author_id {cache.get('author_id')} → {author_id}, "
            f"$unset babelio_url ({cache.get('babelio_url')}), babelio_publisher"
        )
    else:
        print(f"Cache {CACHE_ID} introuvable : ignoré")

    if not apply:
        print("DRY-RUN : rien n'a été écrit. Relancer avec --apply.")
        return

    update: dict[str, Any] = {"$set": book_set}
    if book_unset:
        update["$unset"] = book_unset
    db.livres.update_one({"_id": BOOK_ID}, update)
    db.auteurs.update_one(
        {"_id": DONNER_ID},
        {"$pull": {"livres": str(BOOK_ID)}, "$set": {"updated_at": now}},
    )
    db.auteurs.update_one(
        {"_id": author_id},
        {"$addToSet": {"livres": str(BOOK_ID)}, "$set": {"updated_at": now}},
    )
    if cache:
        db.livresauteurs_cache.update_one(
            {"_id": CACHE_ID},
            {
                "$set": {"author_id": author_id, "updated_at": now},
                "$unset": {"babelio_url": "", "babelio_publisher": ""},
            },
        )
    print("Réparation appliquée.")


if __name__ == "__main__":
    main()
