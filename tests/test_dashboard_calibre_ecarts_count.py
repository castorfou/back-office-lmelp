"""Tuile « Écarts Calibre » : compteur dans les statistiques du tableau de bord
(Issue #515, spec #510).

Seam : GET /api/dashboard/stats, au-dessus d'une vraie bibliothèque Calibre sur
disque et d'un MongoDB simulé. Le compteur doit égaler celui de l'endpoint des
écarts, et son échec ne doit mettre que sa clé à null.
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from back_office_lmelp.app import app
from tests.test_calibre_ecarts import base, library, serve  # noqa: F401


@pytest.fixture
def client():
    return TestClient(app)


def _autres_sources():
    """Neutralise les autres métriques du tableau de bord."""
    mock_mongodb = MagicMock()
    mock_mongodb.avis_critiques_collection.distinct.return_value = []
    mock_mongodb.episodes_collection.find.return_value = []
    dup = MagicMock()
    dup.get_duplicate_statistics = AsyncMock(return_value={"total_duplicates": 0})
    dup.get_duplicate_authors_statistics = AsyncMock(
        return_value={"total_duplicates": 0}
    )
    orphaned = MagicMock()
    orphaned.get_orphaned_statistics = AsyncMock(return_value={"orphaned_count": 0})
    cache = MagicMock()
    cache.get_cached.return_value = None
    pap = MagicMock()
    pap.count_a_integrer.return_value = 0
    stats = MagicMock()
    stats.get_cache_statistics.return_value = {"episodes_sans_emission": 0}
    return patch.multiple(
        "back_office_lmelp.app",
        get_statistics=AsyncMock(return_value={"totalEpisodes": 1}),
        stats_service=stats,
        mongodb_service=mock_mongodb,
        duplicate_books_service=dup,
        orphaned_avis_service=orphaned,
        dashboard_stats_cache_service=cache,
        pap_remises_service=pap,
    )


class TestCalibreEcartsCountInDashboard:
    def test_count_equals_the_ecarts_endpoint_count(
        self,
        library,  # noqa: F811
        client,
        base,  # noqa: F811
        serve,  # noqa: F811
    ):
        library.add_book(
            "Chanson douce - Prix Goncourt 2016",
            "Slimani| Leïla",
            tags=["guillaume", "lmelp_220101"],
        )
        base.attendus[base.livre_id] = ["lmelp_220101", "lmelp_160313"]

        with serve("guillaume"), _autres_sources():
            attendu = client.get("/api/calibre/ecarts").json()["statistics"][
                "total_ecarts"
            ]
            data = client.get("/api/dashboard/stats").json()

        assert attendu == 3  # auteur + titre + 1 tag manquant
        assert data["calibre_ecarts_count"] == attendu

    def test_count_is_zero_when_nothing_differs(
        self,
        library,  # noqa: F811
        client,
        base,  # noqa: F811
        serve,  # noqa: F811
    ):
        library.add_book("Chanson douce", "Leïla Slimani", tags=["guillaume"])

        with serve("guillaume"), _autres_sources():
            data = client.get("/api/dashboard/stats").json()

        assert data["calibre_ecarts_count"] == 0

    def test_failure_only_nulls_its_own_metric(self, client):
        broken = MagicMock()
        broken.get_ecarts.side_effect = RuntimeError("copie Calibre illisible")

        with (
            patch("back_office_lmelp.app.calibre_matching_service", broken),
            _autres_sources(),
        ):
            response = client.get("/api/dashboard/stats")

        assert response.status_code == 200
        data = response.json()
        assert data["calibre_ecarts_count"] is None
        assert data["statistics"] == {"totalEpisodes": 1}
        assert data["pap_remises_a_integrer_count"] == 0
