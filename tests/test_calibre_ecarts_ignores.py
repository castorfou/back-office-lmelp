"""Écarts Calibre : ignorer un écart (Issue #514, spec #510).

Seam : l'API HTTP, au-dessus d'une vraie bibliothèque Calibre sur disque et d'un
MongoDB simulé. Les ignores passent par un vrai `MongoDBService` dont la collection
`calibre_ecarts_ignores` est un faux en mémoire (upsert / delete / find).
"""

from unittest.mock import MagicMock, patch

import pytest
from bson import ObjectId
from fastapi.testclient import TestClient

from back_office_lmelp.app import app
from back_office_lmelp.services.calibre_matching_service import (
    CalibreMatchingService,
)
from back_office_lmelp.services.mongodb_service import (
    CALIBRE_ECARTS_IGNORES_COLLECTION,
    MongoDBService,
)
from tests.fixtures.calibre_library import CalibreLibrary
from tests.test_calibre_freshness import make_service


class FakeIgnoresCollection:
    """Collection en mémoire : un document par clé (upsert sur `cle`)."""

    def __init__(self):
        self.docs: dict[str, dict] = {}

    def update_one(self, filtre, update, upsert=False):
        cle = filtre["cle"]
        if cle not in self.docs and upsert:
            self.docs[cle] = dict(update["$setOnInsert"])

    def delete_many(self, filtre):
        self.docs.pop(filtre["cle"], None)

    def find(self, filtre):
        return [dict(d) for d in self.docs.values()]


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
def livre():
    livre_id = str(ObjectId())
    auteur_id = str(ObjectId())
    return {
        "id": livre_id,
        "livres": [{"_id": livre_id, "titre": "Chanson douce", "auteur_id": auteur_id}],
        "auteurs": [{"_id": auteur_id, "nom": "Leïla Slimani"}],
        "attendus": {livre_id: ["lmelp_220101", "lmelp_160313", "lmelp_x"]},
    }


@pytest.fixture
def serve(library, livre, collection):
    def _serve(tag="guillaume"):
        mongo = MagicMock()
        mongo.get_all_books.return_value = livre["livres"]
        mongo.get_all_authors.return_value = livre["auteurs"]
        mongo.get_expected_calibre_tags.side_effect = lambda ids: {
            i: livre["attendus"][i] for i in ids if i in livre["attendus"]
        }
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


def _ajoute_livre(library):
    library.add_book(
        "Chanson douce - Prix Goncourt 2016",
        "Slimani| Leïla",
        tags=["guillaume", "lu", "babelio", "lmelp_220101"],
    )


def _cle_tag(data, tag):
    (ligne,) = data["tags"]
    return next(e["cle"] for e in ligne["ecarts"] if e["tag"] == tag)


def _ignorer(client, cle):
    return client.post("/api/calibre/ecarts/ignorer", json={"cle": cle})


class TestIgnorerEcart:
    def test_ignored_tag_disappears_but_other_tags_and_counts_remain(
        self, library, client, serve
    ):
        _ajoute_livre(library)
        with serve():
            avant = client.get("/api/calibre/ecarts").json()
            assert avant["statistics"]["total_ecarts"] == 4
            r = _ignorer(client, _cle_tag(avant, "lmelp_160313"))
            assert r.status_code == 200
            apres = client.get("/api/calibre/ecarts").json()

        (ligne,) = apres["tags"]
        assert ligne["tags_manquants"] == ["lmelp_x"]
        assert apres["statistics"]["total_tags_manquants"] == 1
        assert apres["statistics"]["total_ecarts"] == 3
        assert apres["statistics"]["total_ignores"] == 1
        (ignore,) = apres["ignores"]
        assert ignore["tag"] == "lmelp_160313"
        assert ignore["libelle"] == "Tag manquant : lmelp_160313"

    def test_ignoring_every_gap_of_a_kind_removes_the_row(self, library, client, serve):
        _ajoute_livre(library)
        with serve():
            data = client.get("/api/calibre/ecarts").json()
            _ignorer(client, data["auteurs"][0]["cle"])
            _ignorer(client, data["titres"][0]["cle"])
            apres = client.get("/api/calibre/ecarts").json()

        assert apres["auteurs"] == apres["titres"] == []
        assert apres["statistics"]["total_ecarts"] == 2
        assert [i["type"] for i in apres["ignores"]] == ["auteur", "titre"]

    def test_ignore_is_idempotent_one_document_per_key(
        self, library, client, serve, collection
    ):
        _ajoute_livre(library)
        with serve():
            cle = _cle_tag(client.get("/api/calibre/ecarts").json(), "lmelp_x")
            assert _ignorer(client, cle).status_code == 200
            assert _ignorer(client, cle).status_code == 200
            data = client.get("/api/calibre/ecarts").json()

        assert list(collection.docs) == [cle]
        assert data["statistics"]["total_ignores"] == 1

    def test_unknown_key_is_404_and_stores_nothing(
        self, library, client, serve, collection
    ):
        _ajoute_livre(library)
        with serve():
            assert _ignorer(client, "tag_manquant|0|x|lmelp_nope").status_code == 404
        assert collection.docs == {}

    def test_un_ignore_brings_the_gap_back_and_is_idempotent(
        self, library, client, serve
    ):
        _ajoute_livre(library)
        with serve():
            cle = _cle_tag(client.get("/api/calibre/ecarts").json(), "lmelp_x")
            _ignorer(client, cle)
            for _ in range(2):
                r = client.post(
                    "/api/calibre/ecarts/ne-plus-ignorer", json={"cle": cle}
                )
                assert r.status_code == 200
            data = client.get("/api/calibre/ecarts").json()

        assert data["ignores"] == []
        assert data["statistics"]["total_ecarts"] == 4

    def test_gap_with_different_content_on_same_book_reappears(
        self, library, client, serve, livre
    ):
        _ajoute_livre(library)
        with serve():
            data = client.get("/api/calibre/ecarts").json()
            _ignorer(client, _cle_tag(data, "lmelp_x"))
            # Nouvelle émission : un nouveau tag est attendu pour le livre
            livre["attendus"][livre["id"]].append("lmelp_nelly_kaprielian")
            apres = client.get("/api/calibre/ecarts").json()

        (ligne,) = apres["tags"]
        assert ligne["tags_manquants"] == ["lmelp_160313", "lmelp_nelly_kaprielian"]

    def test_ignore_without_its_gap_is_not_listed_nor_purged(
        self, library, client, serve, livre, collection
    ):
        _ajoute_livre(library)
        with serve():
            cle = _cle_tag(client.get("/api/calibre/ecarts").json(), "lmelp_x")
            _ignorer(client, cle)
            # L'écart disparaît (tag retiré des attendus) : l'ignore n'est plus listé
            livre["attendus"][livre["id"]].remove("lmelp_x")
            apres = client.get("/api/calibre/ecarts").json()
            assert apres["ignores"] == []
            # ... mais il n'est pas purgé : si l'écart revient, il reste ignoré
            livre["attendus"][livre["id"]].append("lmelp_x")
            retour = client.get("/api/calibre/ecarts").json()

        assert cle in collection.docs
        assert retour["statistics"]["total_ignores"] == 1
        assert "lmelp_x" not in retour["tags"][0]["tags_manquants"]


class TestInvalidationDashboard:
    def test_ignores_collection_is_watched_by_dashboard_cache(self):
        from back_office_lmelp.services.dashboard_stats_invalidation_listener import (
            DASHBOARD_WATCHED_COLLECTIONS,
        )

        assert CALIBRE_ECARTS_IGNORES_COLLECTION in (DASHBOARD_WATCHED_COLLECTIONS)
