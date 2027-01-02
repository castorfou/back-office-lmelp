"""Livres et scores envoyés au plugin Calibre (Issue #561).

Seam : l'API HTTP, sur une vraie bibliothèque Calibre (`metadata.db`) et le vrai
`mongodb_service` branché sur mongomock, aux types réels (`avis.livre_oid` str,
`livres._id` ObjectId).
"""

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from unittest.mock import patch

import mongomock
import pytest
from bson import ObjectId
from fastapi.testclient import TestClient
from pymongo.errors import ServerSelectionTimeoutError

from back_office_lmelp.app import app
from back_office_lmelp.services.calibre_matching_service import CalibreMatchingService
from back_office_lmelp.services.mongodb_service import mongodb_service
from back_office_lmelp.services.recommendation_service import RecommendationService
from tests.fixtures.calibre_library import CalibreLibrary
from tests.test_calibre_freshness import make_service


URL = "/api/applis/plugin-calibre/livres"
TAG = "guillaume"
# Livres inventés. Chaque critique actif doit avoir au moins 10 avis.
TITRES = [
    "Le Phare immobile",
    "Trois hivers",
    "Brouillons",
    "La Gare oubliée",
    "Nuit de craie",
    "Un jardin sec",
    "Les Cartographes",
    "Verglas",
    "Petite marée",
    "Douze lampes",
    "Le Dernier tram",
]
SEUL = "Un seul avis"


class Base:
    """Base lmelp factice et sa bibliothèque Calibre."""

    def __init__(self, db: Any, calibre: CalibreLibrary) -> None:
        self.db = db
        self.calibre = calibre
        self.auteur = db.auteurs.insert_one({"nom": "Anne Exemple"}).inserted_id
        self.livres = {titre: self.ajouter_livre(titre) for titre in [*TITRES, SEUL]}
        critiques = [str(ObjectId()), str(ObjectId())]
        for rang, titre in enumerate(TITRES):
            self.noter(critiques[0], titre, 5 + rang % 5)
            self.noter(critiques[1], titre, 6 + rang % 4)
        self.noter(critiques[0], SEUL, 9)

    def ajouter_livre(self, titre: str) -> str:
        return str(
            self.db.livres.insert_one(
                {
                    "titre": titre,
                    "auteur_id": self.auteur,
                    "url_babelio": f"https://www.babelio.com/livres/{len(titre)}",
                    "episodes": [],
                    "avis_critiques": [],
                }
            ).inserted_id
        )

    def noter(self, critique: str, titre: str, note: int) -> None:
        self.db.avis.insert_one(
            {"critique_oid": critique, "livre_oid": self.livres[titre], "note": note}
        )

    def dans_calibre(self, titre: str, note: int | None = None) -> int:
        calibre_id = self.calibre.add_book(titre, "Exemple| Anne", tags=[TAG])
        if note:
            self.calibre.add_details(calibre_id, rating=note)
        return calibre_id


@pytest.fixture
def base(tmp_path: Path) -> Iterator[Base]:
    db: Any = mongomock.MongoClient().db
    with patch.multiple(
        mongodb_service,
        db=db,
        livres_collection=db.livres,
        auteurs_collection=db.auteurs,
        avis_collection=db.avis,
    ):
        yield Base(db, CalibreLibrary(tmp_path))


@pytest.fixture
def client(base: Base) -> Iterator[TestClient]:
    service = make_service(base.calibre, TAG)
    with patch.multiple(
        "back_office_lmelp.app",
        calibre_service=service,
        calibre_matching_service=CalibreMatchingService(service, mongodb_service, TAG),
        recommendation_service=RecommendationService(service, mongodb_service),
    ):
        yield TestClient(app)


def livres(client: TestClient) -> dict[int, dict[str, Any]]:
    reponse = client.get(URL)
    assert reponse.status_code == 200, reponse.text
    return {livre["calibre_id"]: livre for livre in reponse.json()["livres"]}


def test_un_livre_associe_arrive_avec_son_score_et_son_lien(
    base: Base, client: TestClient
) -> None:
    base.dans_calibre("Trois hivers", note=8)
    calibre_id = base.dans_calibre("Verglas")

    livre = livres(client)[calibre_id]

    score = livre.pop("score")
    assert 1 <= score <= 10
    assert livre == {
        "calibre_id": calibre_id,
        "livre_id": base.livres["Verglas"],
        "url_babelio": "https://www.babelio.com/livres/7",
        "masque_moyenne": 8.0,
        "nb_critiques": 2,
    }


def test_un_livre_sans_score_arrive_quand_meme(base: Base, client: TestClient) -> None:
    """Un livre que j'ai déjà noté n'est plus recommandé, mais garde son lien."""
    calibre_id = base.dans_calibre("Trois hivers", note=8)

    assert livres(client)[calibre_id] == {
        "calibre_id": calibre_id,
        "livre_id": base.livres["Trois hivers"],
        "url_babelio": "https://www.babelio.com/livres/12",
        "score": None,
        "masque_moyenne": None,
        "nb_critiques": None,
    }


def test_un_livre_note_par_un_seul_critique_a_un_score(
    base: Base, client: TestClient
) -> None:
    base.dans_calibre("Trois hivers", note=8)
    calibre_id = base.dans_calibre(SEUL)

    livre = livres(client)[calibre_id]
    assert livre["nb_critiques"] == 1
    assert livre["score"] is not None


def test_une_association_refusee_n_est_pas_envoyee(
    base: Base, client: TestClient
) -> None:
    refuse, garde = base.dans_calibre("Verglas"), base.dans_calibre("Brouillons")
    base.db.calibre_associations_refusees.insert_one(
        {
            "calibre_id": refuse,
            "mongo_livre_id": ObjectId(base.livres["Verglas"]),
            "refuse_le": datetime.now(UTC),
        }
    )

    assert set(livres(client)) == {garde}


def test_les_scores_sont_ceux_de_la_page_recommandations(
    base: Base, client: TestClient
) -> None:
    base.dans_calibre("Trois hivers", note=8)
    for titre in TITRES[2:]:
        base.dans_calibre(titre)

    page = client.get("/api/recommendations/me?top_n=100").json()

    assert len(page) == len(TITRES) - 1
    recus = {livre["livre_id"]: livre for livre in livres(client).values()}
    for reco in page:
        if reco["livre_id"] in recus:
            livre = recus[reco["livre_id"]]
            assert livre["score"] == reco["score_hybride"]
            assert livre["masque_moyenne"] == reco["masque_mean"]
            assert livre["nb_critiques"] == reco["masque_count"]


def test_sans_aucune_note_dans_calibre_les_livres_arrivent_sans_score(
    base: Base, client: TestClient
) -> None:
    calibre_id = base.dans_calibre("Verglas")

    assert livres(client)[calibre_id]["score"] is None


def test_une_correction_recente_est_prise_en_compte(
    base: Base, client: TestClient
) -> None:
    """Les pages gardent ces données 5 minutes ; « Actualiser » n'attend pas."""
    calibre_id = base.dans_calibre("Verglas")
    livres(client)
    client.get("/api/calibre/matching")

    base.db.livres.update_one(
        {"titre": "Verglas"}, {"$set": {"url_babelio": "https://corrige"}}
    )

    assert livres(client)[calibre_id]["url_babelio"] == "https://corrige"


def test_une_vraie_absence_de_livres_n_est_pas_une_panne(
    base: Base, client: TestClient
) -> None:
    assert livres(client) == {}


def _panne(*args: Any, **kwargs: Any) -> Any:
    raise ServerSelectionTimeoutError("panne voulue")


LECTURES_MONGO = [
    pytest.param("livres", "find", id="livres"),
    pytest.param("auteurs", "find", id="auteurs"),
    pytest.param("avis", "aggregate", id="avis"),
    pytest.param("calibre_associations_refusees", "find", id="refus"),
]


class TestPannes:
    """Une panne n'est jamais une liste vide ou incomplète."""

    @pytest.mark.parametrize(("collection", "lecture"), LECTURES_MONGO)
    def test_mongodb_en_panne(
        self, base: Base, client: TestClient, collection: str, lecture: str
    ) -> None:
        base.dans_calibre("Trois hivers", note=8)
        base.dans_calibre("Verglas")

        with patch.object(base.db[collection], lecture, _panne):
            assert client.get(URL).status_code == 503
        assert len(livres(client)) == 2  # et la panne ne laisse rien derrière elle

    def test_mongodb_jamais_connecte(self, base: Base, client: TestClient) -> None:
        base.dans_calibre("Verglas")

        with patch.multiple(
            mongodb_service,
            db=None,
            livres_collection=None,
            auteurs_collection=None,
            avis_collection=None,
        ):
            assert client.get(URL).status_code == 503

    def test_avis_jamais_connectes(self, base: Base, client: TestClient) -> None:
        base.dans_calibre("Trois hivers", note=8)

        with patch.object(mongodb_service, "avis_collection", None):
            assert client.get(URL).status_code == 503

    def test_copie_servie_illisible(self, base: Base, client: TestClient) -> None:
        base.dans_calibre("Verglas")
        livres(client)
        base.calibre.db_path.write_bytes(b"pas une base SQLite" * 100)

        assert client.get(URL).status_code == 503

    def test_copie_servie_absente_au_demarrage(
        self, base: Base, tmp_path: Path
    ) -> None:
        base.calibre.db_path.unlink()
        service = make_service(base.calibre, TAG)
        with patch.multiple(
            "back_office_lmelp.app",
            calibre_matching_service=CalibreMatchingService(
                service, mongodb_service, TAG
            ),
            recommendation_service=RecommendationService(service, mongodb_service),
        ):
            assert TestClient(app).get(URL).status_code == 503

    def test_calcul_impossible(self, base: Base, client: TestClient) -> None:
        base.dans_calibre("Trois hivers", note=8)

        with patch(
            "back_office_lmelp.services.recommendation_service.SVD",
            side_effect=ValueError("calcul impossible"),
        ):
            assert client.get(URL).status_code == 500


class TestPagesExistantes:
    """Les pages de lmelp gardent leur comportement pendant une panne."""

    @pytest.mark.parametrize(("collection", "lecture"), LECTURES_MONGO[:3:2])
    def test_recommandations_vides(
        self, base: Base, client: TestClient, collection: str, lecture: str
    ) -> None:
        base.dans_calibre("Trois hivers", note=8)

        with patch.object(base.db[collection], lecture, _panne):
            reponse = client.get("/api/recommendations/me")

        assert (reponse.status_code, reponse.json()) == (200, [])

    def test_recommandations_sans_nom_d_auteur(
        self, base: Base, client: TestClient
    ) -> None:
        base.dans_calibre("Trois hivers", note=8)

        with patch.object(base.db.auteurs, "find", _panne):
            page = client.get("/api/recommendations/me").json()

        assert {reco["auteur_nom"] for reco in page} == {""}

    def test_associations_vides(self, base: Base, client: TestClient) -> None:
        base.dans_calibre("Verglas")

        with patch.object(base.db.livres, "find", _panne):
            reponse = client.get("/api/calibre/matching")

        assert (reponse.status_code, reponse.json()["matches"]) == (200, [])

    def test_refus_illisibles_ignores(self, base: Base, client: TestClient) -> None:
        base.dans_calibre("Verglas")

        with patch.object(base.db.calibre_associations_refusees, "find", _panne):
            page = client.get("/api/calibre/matching").json()

        assert len(page["matches"]) == 1

    def test_copie_servie_illisible(self, base: Base, client: TestClient) -> None:
        base.calibre.db_path.write_bytes(b"pas une base SQLite" * 100)

        assert client.get("/api/recommendations/me").json() == []
        assert client.get("/api/calibre/matching").json()["matches"] == []
