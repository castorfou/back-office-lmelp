"""L'URL Babelio écartée par l'utilisateur sort du cache (Issue #447).

Document réel de livresauteurs_cache (prod) : Babelio proposait pour le livre de
Marco Pesatori la page d'un livre de Christophe Donner.
"""

from unittest.mock import patch

import mongomock
from bson import ObjectId

from back_office_lmelp.services.livres_auteurs_cache_service import (
    LivresAuteursCacheService,
)


CACHE_ID = ObjectId("6b0c886f95e05f37a91383ee")  # pragma: allowlist secret
EMILIO_URL = (
    "https://www.babelio.com/livres/Donner-Emilio-ou-la-petite-lecon-de-litterature"
    "/193347"
)


def test_clear_babelio_suggestion_removes_url_and_publisher():
    collection = mongomock.MongoClient().db.livresauteurs_cache
    collection.insert_one(
        {
            "_id": CACHE_ID,
            "auteur": "Marco Pesatori",
            "titre": "Petite leçon d'astrologie, avec Marilyn, Proust et les autres",
            "editeur": "Flammarion",
            "status": "mongo",
            "babelio_url": EMILIO_URL,
            "babelio_publisher": "L'Ecole des loisirs",
        }
    )
    with patch(
        "back_office_lmelp.services.livres_auteurs_cache_service.mongodb_service"
    ) as mock_mongodb:
        mock_mongodb.get_collection.return_value = collection

        assert LivresAuteursCacheService().clear_babelio_suggestion(CACHE_ID) is True

    entry = collection.find_one({"_id": CACHE_ID})
    assert "babelio_url" not in entry
    assert "babelio_publisher" not in entry
    assert entry["editeur"] == "Flammarion"
    assert entry["status"] == "mongo"
