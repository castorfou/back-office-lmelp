"""Valider un livre du résumé qui n'a pas d'entrée de cache (Issue #451).

Livres et Auteurs complète un cache partiel avec les livres du résumé sans entrée
(« Betty Book » de Frédéric Ciriez, émission du 21/01/2018). Les valider créait bien
le livre en base, mais aucune entrée de cache ne passait en « mongo » : le livre
revenait « à valider » au rechargement.
"""

from unittest.mock import patch

from bson import ObjectId

from back_office_lmelp.services.collections_management_service import (
    CollectionsManagementService,
)


EPISODE_OID = "678ccfada414f229887782a7"  # pragma: allowlist secret
AVIS_CRITIQUE_ID = "678ccfb4a414f229887782a8"  # pragma: allowlist secret


def _valider(book_data, cache_existant):
    service = CollectionsManagementService()
    author_id, book_id, nouveau_cache_id = ObjectId(), ObjectId(), ObjectId()
    with (
        patch.object(service, "mongodb_service") as mongodb,
        patch(
            "back_office_lmelp.services.livres_auteurs_cache_service.livres_auteurs_cache_service"
        ) as cache,
    ):
        mongodb.create_author_if_not_exists.return_value = author_id
        mongodb.create_book_if_not_exists.return_value = book_id
        mongodb.update_book_validation.return_value = True
        # la validation corrige aussi la ligne du résumé : l'avis doit exister
        mongodb.get_avis_critique_by_id.return_value = {
            "summary": "| Frédéric Ciriez | Betty Book | Verticales |\n"
        }
        cache.get_books_by_episode_oid.return_value = cache_existant
        cache.create_cache_entry.return_value = nouveau_cache_id
        cache.mark_as_processed.return_value = True
        cache.is_summary_corrected.return_value = False

        result = service.handle_book_validation(book_data)

    return result, cache, nouveau_cache_id, author_id, book_id


VALIDATION = {
    "cache_id": None,
    "episode_oid": EPISODE_OID,
    "avis_critique_id": AVIS_CRITIQUE_ID,
    # formulaire de validation : titre corrigé par Babelio
    "auteur": "Frédéric Ciriez",
    "titre": "BettieBook",
    "editeur": "Verticales",
    "user_validated_author": "Frédéric Ciriez",
    "user_validated_title": "BettieBook",
    "user_validated_publisher": "Verticales",
    # livre tel qu'il est dans le résumé
    "titre_resume": "Betty Book",
    "auteur_resume": "Frédéric Ciriez",
    "programme": False,
}


def test_valider_un_livre_sans_entree_de_cache_le_marque_traite():
    autre_livre = {
        "_id": ObjectId(),
        "auteur": "Jean Rolin",
        "titre": "Le traquet kurde",
        "status": "mongo",
    }

    result, cache, nouveau_cache_id, author_id, book_id = _valider(
        dict(VALIDATION), [autre_livre]
    )

    assert result["success"] is True
    avis_critique_id, entree = cache.create_cache_entry.call_args.args
    assert avis_critique_id == ObjectId(AVIS_CRITIQUE_ID)
    assert entree["episode_oid"] == EPISODE_OID
    assert entree["titre"] == "Betty Book"  # le titre du résumé, que la page compare
    assert entree["auteur"] == "Frédéric Ciriez"
    assert entree["programme"] is False
    cache.mark_as_processed.assert_called_once()
    assert cache.mark_as_processed.call_args.args[:3] == (
        nouveau_cache_id,
        author_id,
        book_id,
    )


def test_un_livre_qui_a_deja_son_entree_de_cache_n_en_cree_pas_une_autre():
    entree = {
        "_id": ObjectId(),
        "auteur": "Frédéric Ciriez",
        "titre": "BettieBook",
        "status": "suggested",
    }

    _, cache, _, _, _ = _valider(dict(VALIDATION), [entree])

    cache.create_cache_entry.assert_not_called()
    assert cache.mark_as_processed.call_args.args[0] == entree["_id"]
