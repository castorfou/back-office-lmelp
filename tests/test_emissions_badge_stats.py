"""Tests TDD pour les statistiques de badges d'émissions (Issue #185)."""

from unittest.mock import MagicMock, patch


class TestEmissionsBadgeStatistics:
    """Tests pour les statistiques de comptage des badges d'émissions."""

    def setup_method(self):
        """Setup pour chaque test."""
        # Importer stats_service
        from back_office_lmelp.services.stats_service import stats_service

        self.stats_service = stats_service

        # Patcher mongodb_service après l'import
        self.mock_mongodb = MagicMock()
        self.stats_service.mongodb_service = self.mock_mongodb

    def teardown_method(self):
        """Teardown après chaque test."""
        # Réinitialiser mongodb_service à None pour éviter les side effects
        self.stats_service.mongodb_service = None

    def test_get_cache_statistics_should_include_emissions_badge_stats(self):
        """
        Test TDD: Les statistiques du cache doivent inclure les nouvelles métriques.

        Nouvelles métriques:
        - emissions_sans_avis: Nombre de pastilles grises (⚪)
        - emissions_with_problems: Nombre de pastilles rouges (🔴) + jaunes (🟡)
        """
        # Mock des autres services nécessaires
        self.mock_mongodb.get_collection = MagicMock()

        # Mock cache_service pour retourner stats de base
        mock_cache_service = MagicMock()
        mock_cache_service.get_statistics_from_cache.return_value = {
            "couples_en_base": 100,
            "episodes_non_traites": 10,
        }
        self.stats_service.cache_service = mock_cache_service

        # Mock les méthodes de comptage privées
        with (
            patch.object(
                self.stats_service, "_count_books_without_url_babelio", return_value=15
            ),
            patch.object(
                self.stats_service, "_count_authors_without_url_babelio", return_value=8
            ),
            patch.object(
                self.stats_service, "_get_last_episode_date", return_value="2025-10-15"
            ),
            patch.object(
                self.stats_service,
                "_count_episodes_without_avis_critiques",
                return_value=5,
            ),
            patch.object(
                self.stats_service,
                "_count_avis_critiques_without_analysis",
                return_value=3,
            ),
            patch.object(
                self.stats_service, "_count_emissions_sans_avis", return_value=12
            ),
            patch.object(
                self.stats_service, "_count_emissions_with_problems", return_value=8
            ),
        ):
            # EXECUTE
            stats = self.stats_service.get_cache_statistics()

        # ASSERT: Les nouvelles métriques doivent être présentes
        assert "emissions_sans_avis" in stats
        assert "emissions_with_problems" in stats
        assert stats["emissions_sans_avis"] == 12  # 12 pastilles grises
        assert stats["emissions_with_problems"] == 8  # 8 pastilles rouge+jaune

    def test_count_emissions_sans_avis_should_return_zero_if_all_have_avis(self):
        """Test TDD: Retourner 0 si toutes les émissions ont des avis extraits."""
        # Mock emissions collection retourne une liste vide
        mock_emissions_col = MagicMock()
        mock_emissions_col.find.return_value = []
        self.mock_mongodb.get_collection.return_value = mock_emissions_col

        # EXECUTE
        count = self.stats_service._count_emissions_sans_avis()

        # ASSERT
        assert count == 0

    def test_count_emissions_with_problems_should_return_zero_if_all_perfect(self):
        """Test TDD: Retourner 0 si toutes les émissions sont parfaites (🟢)."""
        # Mock emissions collection retourne une liste vide
        mock_emissions_col = MagicMock()
        mock_emissions_col.find.return_value = []
        self.mock_mongodb.get_collection.return_value = mock_emissions_col

        # EXECUTE
        count = self.stats_service._count_emissions_with_problems()

        # ASSERT
        assert count == 0
