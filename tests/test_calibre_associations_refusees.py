"""Associations Calibre refusées (Issue #513, spec #510).

Seam : l'API HTTP, au-dessus d'une vraie bibliothèque Calibre sur disque et d'un
MongoDB simulé aux types réels (`livres._id` ObjectId rendu en str par
`get_all_books`, identifiant Calibre entier). Les refus sont conservés par un faux
dépôt qui reproduit l'idempotence de la collection.
"""

from datetime import datetime
from unittest.mock import MagicMock, patch

import pytest
from bson import ObjectId
from fastapi.testclient import TestClient

from back_office_lmelp.app import app
from back_office_lmelp.services.calibre_matching_service import (
    CalibreMatchingService,
)
from tests.fixtures.calibre_library import CalibreLibrary
from tests.test_calibre_freshness import make_service


@pytest.fixture
def library(tmp_path):
    return CalibreLibrary(tmp_path)


@pytest.fixture
def client():
    return TestClient(app)


class BaseFerrante:
    """Base simulée : les tomes 2 à 4 de L'amie prodigieuse (auteur unique)."""

    def __init__(self):
        self.auteur_id = str(ObjectId())
        self.auteurs = [{"_id": self.auteur_id, "nom": "Elena Ferrante"}]
        self.tomes = {n: str(ObjectId()) for n in (2, 3, 4)}
        titres = {
            2: "L'amie prodigieuse, tome 2 : Le nouveau nom",
            3: "L'amie prodigieuse, tome 3 : Celle qui fuit et celle qui reste",
            4: "L'amie prodigieuse, tome 4 : L'enfant perdue",
        }
        self.livres = [
            {"_id": self.tomes[n], "titre": titres[n], "auteur_id": self.auteur_id}
            for n in (2, 3, 4)
        ]
        self.attendus = {self.tomes[2]: ["lmelp_160313"]}
        self.refus: dict[tuple[int, str], datetime] = {}


@pytest.fixture
def base():
    return BaseFerrante()


@pytest.fixture
def serve(library, base):
    def _serve(tag="guillaume"):
        mongo = MagicMock()
        mongo.get_all_books.side_effect = lambda: [dict(x) for x in base.livres]
        mongo.get_all_authors.return_value = base.auteurs
        mongo.get_expected_calibre_tags.side_effect = lambda ids: {
            i: base.attendus[i] for i in ids if i in base.attendus
        }

        def refuser(calibre_id, livre_id):
            base.refus.setdefault((calibre_id, livre_id), datetime(2026, 12, 13))

        def annuler(calibre_id, livre_id):
            base.refus.pop((calibre_id, livre_id), None)

        mongo.get_associations_refusees.side_effect = lambda: [
            {"calibre_id": c, "mongo_livre_id": m, "refuse_le": d}
            for (c, m), d in base.refus.items()
        ]
        mongo.refuser_association.side_effect = refuser
        mongo.annuler_refus_association.side_effect = annuler
        service = make_service(library, tag)
        matching = CalibreMatchingService(service, mongo, virtual_library_tag=tag)
        return patch.multiple(
            "back_office_lmelp.app",
            calibre_service=service,
            calibre_matching_service=matching,
        )

    return _serve


@pytest.fixture
def ferrante(library):
    """Calibre : tome 1, tome 2 « Le nouveau nom », tomes 3 et 4 en titre complet."""
    ids = {
        1: library.add_book(
            "L'amie prodigieuse", "Ferrante| Elena", tags=["guillaume"]
        ),
        2: library.add_book("Le nouveau nom", "Ferrante| Elena", tags=["guillaume"]),
        3: library.add_book(
            "L'amie prodigieuse, tome 3 : Celle qui fuit et celle qui reste",
            "Ferrante| Elena",
            tags=["guillaume"],
        ),
        4: library.add_book(
            "L'amie prodigieuse, tome 4 : L'enfant perdue",
            "Ferrante| Elena",
            tags=["guillaume"],
        ),
    }
    return ids


def association(client, base, tome):
    """(titre Calibre associé, écarts) du livre de la base, via /ecarts."""
    data = client.get("/api/calibre/ecarts").json()
    livre = base.tomes[tome]
    titres = [t for t in data["titres"] if t["mongo_livre_id"] == livre]
    tags = [t for t in data["tags"] if t["mongo_livre_id"] == livre]
    return data, titres, tags


class TestRefuserAssociation:
    def test_ferrante_tome2_is_associated_to_the_wrong_book_then_the_right_one(
        self, client, base, serve, ferrante
    ):
        with serve():
            _, titres, tags = association(client, base, 2)
            # Avant : tome 2 associé à « L'amie prodigieuse » (tome 1)
            assert [t["calibre_id"] for t in titres] == [ferrante[1]]
            assert tags[0]["calibre_title"] == "L'amie prodigieuse"

            reponse = client.post(
                "/api/calibre/associations-refusees",
                json={"calibre_id": ferrante[1], "mongo_livre_id": base.tomes[2]},
            )
            assert reponse.status_code == 200

            data, titres, tags = association(client, base, 2)

        # Après : tome 2 associé à « Le nouveau nom », qui montre le tag manquant
        assert [t["calibre_id"] for t in titres] == [ferrante[2]]
        (livre,) = tags
        assert livre["calibre_id"] == ferrante[2]
        assert livre["tags_manquants"] == ["lmelp_160313"]
        assert all(e["calibre_id"] != ferrante[1] for e in data["titres"])

    def test_refusing_twice_creates_no_duplicate(self, client, base, serve, ferrante):
        corps = {"calibre_id": ferrante[1], "mongo_livre_id": base.tomes[2]}
        with serve():
            for _ in range(2):
                assert (
                    client.post("/api/calibre/associations-refusees", json=corps)
                ).status_code == 200
            data = client.get("/api/calibre/ecarts").json()

        assert len(base.refus) == 1
        assert len(data["associations_refusees"]) == 1

    def test_refused_list_shows_applicable_refusals_and_cancelling_restores(
        self, client, base, serve, ferrante
    ):
        corps = {"calibre_id": ferrante[1], "mongo_livre_id": base.tomes[2]}
        with serve():
            client.post("/api/calibre/associations-refusees", json=corps)
            data = client.get("/api/calibre/ecarts").json()
            (refus,) = data["associations_refusees"]
            assert refus["calibre_id"] == ferrante[1]
            assert refus["calibre_title"] == "L'amie prodigieuse"
            assert refus["mongo_livre_id"] == base.tomes[2]
            assert refus["mongo_titre"].endswith("Le nouveau nom")
            assert refus["mongo_auteur"] == "Elena Ferrante"

            reponse = client.delete("/api/calibre/associations-refusees", params=corps)
            assert reponse.status_code == 200
            # Annuler une seconde fois reste sans effet ni erreur
            assert (
                client.delete("/api/calibre/associations-refusees", params=corps)
            ).status_code == 200
            data = client.get("/api/calibre/ecarts").json()
            _, titres, _ = association(client, base, 2)

        assert data["associations_refusees"] == []
        assert [t["calibre_id"] for t in titres] == [ferrante[1]]

    def test_refusal_whose_books_no_longer_exist_is_not_listed(
        self, client, base, serve, ferrante, library
    ):
        base.refus[(ferrante[1], base.tomes[2])] = datetime(2026, 12, 13)
        base.refus[(999, base.tomes[3])] = datetime(2026, 12, 13)  # Calibre absent
        base.refus[(ferrante[2], str(ObjectId()))] = datetime(2026, 12, 13)  # base

        with serve():
            data = client.get("/api/calibre/ecarts").json()

        assert [r["calibre_id"] for r in data["associations_refusees"]] == [ferrante[1]]

    def test_refusal_applies_to_a_book_outside_virtual_library_never_listed(
        self, client, base, serve, library
    ):
        hors = library.add_book("Le nouveau nom", "Ferrante| Elena", tags=["autre"])
        base.refus[(hors, base.tomes[2])] = datetime(2026, 12, 13)

        with serve():
            data = client.get("/api/calibre/ecarts").json()

        assert data["associations_refusees"] == []

    def test_invalid_livre_id_is_rejected(self, client, base, serve, ferrante):
        with serve():
            reponse = client.post(
                "/api/calibre/associations-refusees",
                json={"calibre_id": ferrante[1], "mongo_livre_id": "pas-un-oid"},
            )
        assert reponse.status_code == 400
        assert base.refus == {}

    def test_mongo_failure_returns_500_on_refuse_and_cancel(
        self, client, base, serve, ferrante
    ):
        with serve():
            from back_office_lmelp import app as app_module

            matching = app_module.calibre_matching_service
            matching._mongodb_service.refuser_association.side_effect = Exception(
                "boom"
            )
            matching._mongodb_service.annuler_refus_association.side_effect = Exception(
                "boom"
            )
            post = client.post(
                "/api/calibre/associations-refusees",
                json={"calibre_id": ferrante[1], "mongo_livre_id": base.tomes[2]},
            )
            delete = client.delete(
                "/api/calibre/associations-refusees",
                params={"calibre_id": ferrante[1], "mongo_livre_id": base.tomes[2]},
            )
        assert post.status_code == 500
        assert post.json() == {"error": "boom"}
        assert delete.status_code == 500


class TestDoublonsDeTitre:
    def test_second_calibre_book_with_same_title_is_tried_when_first_is_refused(
        self, library
    ):
        premier = library.add_book("Le nouveau nom", "Ferrante| Elena", tags=["g"])
        second = library.add_book("Le nouveau nom", "Ferrante| Elena", tags=["g"])
        auteur_id = str(ObjectId())
        livre_id = str(ObjectId())
        mongo = MagicMock()
        mongo.get_all_books.side_effect = lambda: [
            {"_id": livre_id, "titre": "Le nouveau nom", "auteur_id": auteur_id}
        ]
        mongo.get_all_authors.return_value = [
            {"_id": auteur_id, "nom": "Elena Ferrante"}
        ]
        mongo.get_associations_refusees.return_value = [
            {"calibre_id": premier, "mongo_livre_id": livre_id, "refuse_le": None}
        ]
        matching = CalibreMatchingService(
            make_service(library, "g"), mongo, virtual_library_tag="g"
        )

        matches = matching.match_all()

        assert [m["calibre_id"] for m in matches] == [second]


class TestPersistance:
    def test_mongodb_service_upserts_one_document_per_pair_with_real_types(self):
        from back_office_lmelp.services.mongodb_service import MongoDBService

        service = MongoDBService()
        service.db = MagicMock()
        collection = service.db.__getitem__.return_value
        livre_id = str(ObjectId())

        service.refuser_association(7, livre_id)

        filtre = collection.update_one.call_args.args[0]
        assert filtre == {"calibre_id": 7, "mongo_livre_id": ObjectId(livre_id)}
        assert isinstance(filtre["mongo_livre_id"], ObjectId)
        assert collection.update_one.call_args.kwargs["upsert"] is True
        service.db.__getitem__.assert_called_with("calibre_associations_refusees")

        service.annuler_refus_association(7, livre_id)
        collection.delete_one.assert_called_with(filtre)

    def test_collection_is_watched_by_dashboard_invalidation(self):
        from back_office_lmelp.services.dashboard_stats_invalidation_listener import (
            DASHBOARD_WATCHED_COLLECTIONS,
        )

        assert "calibre_associations_refusees" in DASHBOARD_WATCHED_COLLECTIONS
