"""Écarts Calibre : API des écarts typés (Issue #511, spec #510).

Seam : l'API HTTP, au-dessus d'une vraie bibliothèque Calibre sur disque
(`tests/fixtures/calibre_library.py`) et d'un MongoDB simulé aux types réels
(`MongoDBService.get_all_books/get_all_authors` renvoient les ObjectId en str).
"""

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


class Base:
    """Une base simulée (un livre) face à une bibliothèque réelle."""

    def __init__(self):
        self.livre_id = str(ObjectId())
        self.auteur_id = str(ObjectId())
        self.livres = [
            {
                "_id": self.livre_id,
                "titre": "Chanson douce",
                "auteur_id": self.auteur_id,
            }
        ]
        self.auteurs = [{"_id": self.auteur_id, "nom": "Leïla Slimani"}]
        self.attendus: dict[str, list[str]] = {}


@pytest.fixture
def base():
    return Base()


@pytest.fixture
def serve(library, base):
    def _serve(tag=None):
        mongo = MagicMock()
        mongo.get_all_books.return_value = base.livres
        mongo.get_all_authors.return_value = base.auteurs
        mongo.get_expected_calibre_tags.side_effect = lambda ids: {
            i: base.attendus[i] for i in ids if i in base.attendus
        }
        service = make_service(library, tag)
        matching = CalibreMatchingService(service, mongo, virtual_library_tag=tag)
        return patch.multiple(
            "back_office_lmelp.app",
            calibre_service=service,
            calibre_matching_service=matching,
        )

    return _serve


class TestEcartsEndpoint:
    def test_ecarts_typed_with_stable_keys_grouped_by_book(
        self, library, client, base, serve
    ):
        library.add_book(
            "Chanson douce - Prix Goncourt 2016",
            "Slimani| Leïla",
            tags=["guillaume", "lu", "babelio", "lmelp_220101"],
        )
        base.attendus[base.livre_id] = ["lmelp_220101", "lmelp_160313", "lmelp_x"]

        with serve("guillaume"):
            data = client.get("/api/calibre/ecarts").json()
            again = client.get("/api/calibre/ecarts").json()

        (auteur,) = data["auteurs"]
        assert auteur["type"] == "auteur"
        assert auteur["mongodb_author"] == "Leïla Slimani"
        assert auteur["mongo_livre_id"] == base.livre_id
        (titre,) = data["titres"]
        assert titre["type"] == "titre"
        assert titre["mongodb_title"] == "Chanson douce"
        (livre,) = data["tags"]
        assert livre["mongo_livre_id"] == base.livre_id
        assert [e["type"] for e in livre["ecarts"]] == ["tag_manquant"] * 2
        assert [e["tag"] for e in livre["ecarts"]] == ["lmelp_160313", "lmelp_x"]
        assert livre["tags_manquants"] == ["lmelp_160313", "lmelp_x"]
        # « Copier » : tag de bibliothèque virtuelle, notables présents, lmelp attendus
        assert livre["all_tags_to_copy"] == [
            "guillaume",
            "babelio",
            "lu",
            "lmelp_220101",
            "lmelp_160313",
            "lmelp_x",
        ]
        assert data["statistics"] == {
            "total_matches": 1,
            "total_auteurs": 1,
            "total_titres": 1,
            "total_tags_manquants": 2,
            "total_tags_en_trop": 0,
            "total_incoherences": 0,
            "total_ecarts": 4,
            "total_ignores": 0,
        }
        cles = [auteur["cle"], titre["cle"]] + [e["cle"] for e in livre["ecarts"]]
        assert len(set(cles)) == 4
        assert data == again

    def test_old_corrections_endpoint_is_gone(self, client):
        assert client.get("/api/calibre/corrections").status_code in (404, 405)

    def test_book_outside_virtual_library_never_appears(
        self, library, client, base, serve
    ):
        library.add_book("Chanson douce", "Slimani| Leïla", tags=["autre"])
        base.attendus[base.livre_id] = ["lmelp_160313"]

        with serve("guillaume"):
            data = client.get("/api/calibre/ecarts").json()

        assert data["auteurs"] == data["titres"] == data["tags"] == []
        assert data["statistics"]["total_ecarts"] == 0


class TestTagsEnTrop:
    """Tags `lmelp_` présents dans Calibre mais non attendus (Issue #512)."""

    def test_unexpected_lmelp_tags_are_reported_next_to_missing_ones(
        self, library, client, base, serve
    ):
        library.add_book(
            "Chanson douce",
            "Slimani| Leïla",
            tags=[
                "guillaume",
                "lu",
                "Roman",
                "babelio",
                "lmelp_220101",  # attendu
                "lmelp_230315",  # date non attendue
                "lmelp_nelly_kaprielian",  # critique non attendu
                "lmelp_coquille",  # mal formé
            ],
        )
        base.attendus[base.livre_id] = ["lmelp_220101", "lmelp_160313"]

        with serve("guillaume"):
            data = client.get("/api/calibre/ecarts").json()
            again = client.get("/api/calibre/ecarts").json()

        (livre,) = data["tags"]
        en_trop = [e for e in livre["ecarts"] if e["type"] == "tag_en_trop"]
        assert sorted(e["tag"] for e in en_trop) == [
            "lmelp_230315",
            "lmelp_coquille",
            "lmelp_nelly_kaprielian",
        ]
        assert sorted(livre["tags_en_trop"]) == [
            "lmelp_230315",
            "lmelp_coquille",
            "lmelp_nelly_kaprielian",
        ]
        assert livre["tags_manquants"] == ["lmelp_160313"]
        # Un tag qui ne commence pas par lmelp_ n'est jamais un écart
        assert "Roman" not in livre["tags_en_trop"]
        assert "babelio" not in livre["tags_en_trop"]
        # « Copier » ne fait qu'ajouter : aucun tag en trop dedans
        assert livre["all_tags_to_copy"] == [
            "guillaume",
            "babelio",
            "lu",
            "lmelp_220101",
            "lmelp_160313",
        ]
        assert data["statistics"]["total_tags_manquants"] == 1
        assert data["statistics"]["total_tags_en_trop"] == 3
        stats = data["statistics"]
        assert stats["total_ecarts"] == (
            stats["total_auteurs"]
            + stats["total_titres"]
            + stats["total_tags_manquants"]
            + stats["total_tags_en_trop"]
        )
        cles = [e["cle"] for e in livre["ecarts"]]
        assert len(set(cles)) == len(cles) == 4
        assert data == again

    def test_replacement_list_keeps_every_tag_except_the_extra_ones(
        self, library, client, base, serve
    ):
        library.add_book(
            "Chanson douce",
            "Slimani| Leïla",
            tags=[
                "guillaume",
                "lu",
                "Roman",
                "babelio",
                "lmelp_220101",
                "lmelp_230315",  # en trop
                "lmelp_coquille",  # en trop
            ],
        )
        base.attendus[base.livre_id] = ["lmelp_220101", "lmelp_160313"]

        with serve("guillaume"):
            (livre,) = client.get("/api/calibre/ecarts").json()["tags"]

        a_coller = livre["tags_a_remplacer"]
        # Les tags de l'utilisateur restent, les tags en trop partent, le manquant s'ajoute
        assert sorted(a_coller) == sorted(
            ["guillaume", "lu", "Roman", "babelio", "lmelp_220101", "lmelp_160313"]
        )
        assert len(set(a_coller)) == len(a_coller)

    def test_replacement_list_also_covers_a_book_with_only_missing_tags(
        self, library, client, base, serve
    ):
        library.add_book("Chanson douce", "Leïla Slimani", tags=["guillaume", "Roman"])
        base.attendus[base.livre_id] = ["lmelp_160313"]

        with serve("guillaume"):
            (livre,) = client.get("/api/calibre/ecarts").json()["tags"]

        assert livre["tags_en_trop"] == []
        assert sorted(livre["tags_a_remplacer"]) == sorted(
            ["guillaume", "Roman", "lmelp_160313"]
        )

    def test_book_with_only_extra_tags_still_appears(
        self, library, client, base, serve
    ):
        library.add_book(
            "Chanson douce",
            "Leïla Slimani",
            tags=["guillaume", "lmelp_220101", "lmelp_x"],
        )
        base.attendus[base.livre_id] = ["lmelp_220101"]

        with serve("guillaume"):
            data = client.get("/api/calibre/ecarts").json()

        (livre,) = data["tags"]
        assert livre["tags_manquants"] == []
        assert livre["tags_en_trop"] == ["lmelp_x"]
        assert data["statistics"]["total_ecarts"] >= 1

    def test_no_extra_tag_when_book_has_no_expected_tag_but_no_lmelp_tag(
        self, library, client, base, serve
    ):
        library.add_book("Chanson douce", "Leïla Slimani", tags=["guillaume", "lu"])

        with serve("guillaume"):
            data = client.get("/api/calibre/ecarts").json()

        assert data["tags"] == []
