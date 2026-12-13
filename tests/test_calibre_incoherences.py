"""Incohérences Calibre : contradictions internes à la bibliothèque virtuelle (#516).

Seam : l'API HTTP, au-dessus d'une vraie bibliothèque Calibre sur disque (colonne
personnalisée Read comprise) et d'un MongoDB simulé. Les ignores passent par un vrai
`MongoDBService` dont la collection est un faux en mémoire.
"""

from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from back_office_lmelp.app import app
from back_office_lmelp.services.calibre_matching_service import (
    CalibreMatchingService,
)
from back_office_lmelp.services.mongodb_service import MongoDBService
from tests.fixtures.calibre_library import CalibreLibrary
from tests.test_calibre_ecarts_ignores import FakeIgnoresCollection
from tests.test_calibre_freshness import make_service


@pytest.fixture
def library(tmp_path):
    return CalibreLibrary(tmp_path)


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def collection():
    return FakeIgnoresCollection()


@pytest.fixture
def serve(library, collection):
    """Aucun livre dans la base : seuls les livres Calibre sans association."""

    def _serve(tag="guillaume"):
        mongo = MagicMock()
        mongo.get_all_books.return_value = []
        mongo.get_all_authors.return_value = []
        mongo.get_expected_calibre_tags.return_value = {}
        reel = MongoDBService()
        reel.get_collection = lambda nom: collection
        for nom in (
            "get_calibre_ecarts_ignores",
            "ignorer_calibre_ecart",
            "ne_plus_ignorer_calibre_ecart",
        ):
            setattr(mongo, nom, getattr(reel, nom))
        service = make_service(library, tag)
        matching = CalibreMatchingService(service, mongo, virtual_library_tag=tag)
        return patch.multiple(
            "back_office_lmelp.app",
            calibre_service=service,
            calibre_matching_service=matching,
        )

    return _serve


def _regles(data):
    return sorted((i["calibre_title"], i["regle"]) for i in data["incoherences"])


def _ignorer(client, cle):
    return client.post("/api/calibre/ecarts/ignorer", json={"cle": cle})


def _ne_plus_ignorer(client, cle):
    return client.post("/api/calibre/ecarts/ne-plus-ignorer", json={"cle": cle})


class TestDetection:
    def test_each_rule_is_detected_on_unassociated_books(self, library, client, serve):
        library.add_book("Lu sans tag", "A| A", tags=["guillaume"], read=True)
        library.add_book("Lu sans babelio", "B| B", tags=["guillaume", "lu"])
        library.add_book(
            "Lu sur Kindle", "C| C", tags=["guillaume", "lu", "babelio", "onkindle"]
        )
        library.add_book("Cohérent", "D| D", tags=["guillaume", "lu", "babelio"])
        with serve():
            data = client.get("/api/calibre/ecarts").json()

        assert _regles(data) == [
            ("Lu sans babelio", "lu_sans_babelio"),
            ("Lu sans tag", "lu_sans_tag_lu"),
            ("Lu sur Kindle", "lu_avec_onkindle"),
        ]
        assert data["statistics"]["total_incoherences"] == 3
        assert data["statistics"]["total_ecarts"] == 3

    def test_a_book_can_break_several_rules(self, library, client, serve):
        library.add_book("Double", "A| A", tags=["guillaume", "lu", "onkindle"])
        with serve():
            data = client.get("/api/calibre/ecarts").json()

        assert [i["regle"] for i in data["incoherences"]] == [
            "lu_sans_babelio",
            "lu_avec_onkindle",
        ]
        assert len({i["cle"] for i in data["incoherences"]}) == 2

    def test_book_outside_the_virtual_library_is_never_reported(
        self, library, client, serve
    ):
        library.add_book("Hors bibliothèque", "A| A", tags=["lu"], read=True)
        with serve():
            data = client.get("/api/calibre/ecarts").json()

        assert data["incoherences"] == []
        assert data["statistics"]["total_ecarts"] == 0

    def test_book_not_read_has_no_unread_tag_rule(self, library, client, serve):
        library.add_book("Pas lu", "A| A", tags=["guillaume"], read=False)
        with serve():
            data = client.get("/api/calibre/ecarts").json()

        assert data["incoherences"] == []

    def test_list_ecarts_includes_incoherences(self, library, serve):
        library.add_book("Lu sans babelio", "B| B", tags=["guillaume", "lu"])
        with serve():
            from back_office_lmelp import app as app_module

            ecarts = app_module.calibre_matching_service.list_ecarts()

        assert [e["regle"] for e in ecarts] == ["lu_sans_babelio"]


class TestIgnorer:
    def test_ignored_incoherence_leaves_the_section_and_the_counts(
        self, library, client, serve
    ):
        library.add_book("Lu sans babelio", "B| B", tags=["guillaume", "lu"])
        with serve():
            avant = client.get("/api/calibre/ecarts").json()
            assert _ignorer(client, avant["incoherences"][0]["cle"]).status_code == 200
            apres = client.get("/api/calibre/ecarts").json()

        assert apres["incoherences"] == []
        assert apres["statistics"]["total_incoherences"] == 0
        assert apres["statistics"]["total_ecarts"] == 0
        assert apres["statistics"]["total_ignores"] == 1
        (ignore,) = apres["ignores"]
        assert ignore["regle"] == "lu_sans_babelio"
        assert ignore["calibre_title"] == "Lu sans babelio"
        assert ignore["libelle"] == "Incohérence : lu sans tag babelio"

    def test_un_ignore_brings_it_back(self, library, client, serve):
        library.add_book("Lu sans babelio", "B| B", tags=["guillaume", "lu"])
        with serve():
            cle = client.get("/api/calibre/ecarts").json()["incoherences"][0]["cle"]
            _ignorer(client, cle)
            _ne_plus_ignorer(client, cle)
            data = client.get("/api/calibre/ecarts").json()

        assert _regles(data) == [("Lu sans babelio", "lu_sans_babelio")]
        assert data["ignores"] == []

    def test_ignore_survives_the_incoherence_disappearing_then_returning(
        self, library, client, serve
    ):
        livre = library.add_book("Va-et-vient", "B| B", tags=["guillaume", "lu"])
        with serve():
            cle = client.get("/api/calibre/ecarts").json()["incoherences"][0]["cle"]
            _ignorer(client, cle)

            library.set_tags(livre, ["guillaume", "lu", "babelio"])
            disparue = client.get("/api/calibre/ecarts").json()
            assert disparue["incoherences"] == [] and disparue["ignores"] == []

            library.set_tags(livre, ["guillaume", "lu"])
            revenue = client.get("/api/calibre/ecarts").json()

        assert revenue["incoherences"] == []
        assert [i["regle"] for i in revenue["ignores"]] == ["lu_sans_babelio"]

    def test_ignoring_one_rule_leaves_the_other_rule_of_the_same_book(
        self, library, client, serve
    ):
        library.add_book("Double", "A| A", tags=["guillaume", "lu", "onkindle"])
        with serve():
            avant = client.get("/api/calibre/ecarts").json()
            cle = next(
                i["cle"]
                for i in avant["incoherences"]
                if i["regle"] == "lu_avec_onkindle"
            )
            _ignorer(client, cle)
            apres = client.get("/api/calibre/ecarts").json()

        assert [i["regle"] for i in apres["incoherences"]] == ["lu_sans_babelio"]
        assert apres["statistics"]["total_ecarts"] == 1

    def test_unknown_incoherence_key_is_a_404(self, library, client, serve):
        library.add_book("Cohérent", "D| D", tags=["guillaume", "lu", "babelio"])
        with serve():
            r = _ignorer(client, "incoherence|1||lu_sans_babelio")

        assert r.status_code == 404
