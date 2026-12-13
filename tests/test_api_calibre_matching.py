"""Tests pour les endpoints API de matching MongoDB-Calibre (Issue #199)."""

from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client():
    """Client de test FastAPI."""
    from back_office_lmelp.app import app

    return TestClient(app)


class TestCalibreMatchingEndpoint:
    """Tests pour GET /api/calibre/matching."""

    @patch("back_office_lmelp.app.calibre_matching_service")
    def test_returns_matches_and_statistics(self, mock_service, client):
        """Retourne les résultats de matching avec statistiques."""
        mock_service.match_all.return_value = [
            {
                "mongo_livre_id": "abc123",
                "mongo_titre": "Le Lambeau",
                "mongo_auteur": "Philippe Lançon",
                "calibre_id": 42,
                "calibre_title": "Le Lambeau",
                "calibre_authors": ["Lançon, Philippe"],
                "calibre_tags": ["roman"],
                "calibre_read": True,
                "calibre_rating": 8,
                "match_type": "exact",
                "title_differs": False,
                "author_differs": True,
            }
        ]

        response = client.get("/api/calibre/matching")

        assert response.status_code == 200
        data = response.json()
        assert "matches" in data
        assert "statistics" in data
        assert len(data["matches"]) == 1
        assert data["matches"][0]["match_type"] == "exact"
        assert data["statistics"]["total_matches"] == 1
        assert data["statistics"]["exact_matches"] == 1

    @patch("back_office_lmelp.app.calibre_matching_service")
    def test_returns_empty_when_calibre_unavailable(self, mock_service, client):
        """Retourne des résultats vides si Calibre non disponible."""
        mock_service.match_all.return_value = []

        response = client.get("/api/calibre/matching")

        assert response.status_code == 200
        data = response.json()
        assert data["matches"] == []
        assert data["statistics"]["total_matches"] == 0

    @patch("back_office_lmelp.app.calibre_matching_service")
    def test_handles_error_gracefully(self, mock_service, client):
        """Gère les erreurs sans crash."""
        mock_service.match_all.side_effect = Exception("Database error")

        response = client.get("/api/calibre/matching")

        assert response.status_code == 500


class TestCalibreEcartsEndpoint:
    """Tests pour GET /api/calibre/ecarts (cas nominaux : test_calibre_ecarts.py)."""

    @patch("back_office_lmelp.app.calibre_matching_service")
    def test_handles_error_gracefully(self, mock_service, client):
        """Gère les erreurs sans crash."""
        mock_service.get_ecarts.side_effect = Exception("Service error")

        response = client.get("/api/calibre/ecarts")

        assert response.status_code == 500


class TestCalibreCacheInvalidateEndpoint:
    """Tests pour POST /api/calibre/cache/invalidate."""

    @patch("back_office_lmelp.app.calibre_matching_service")
    def test_invalidates_cache(self, mock_service, client):
        """Invalide le cache du matching service."""
        response = client.post("/api/calibre/cache/invalidate")

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        mock_service.invalidate_cache.assert_called_once()

    @patch("back_office_lmelp.app.calibre_matching_service")
    def test_handles_error_gracefully(self, mock_service, client):
        """Gère les erreurs sans crash."""
        mock_service.invalidate_cache.side_effect = Exception("Error")

        response = client.post("/api/calibre/cache/invalidate")

        assert response.status_code == 500
