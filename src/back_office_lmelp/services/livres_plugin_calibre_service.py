"""Livres et scores envoyés au plugin Calibre (Issue #561)."""

from typing import Any

from .calibre_matching_service import CalibreMatchingService
from .recommendation_service import RecommendationService


def livres_pour_le_plugin(
    matching: CalibreMatchingService, recommandations: RecommendationService
) -> list[dict[str, Any]]:
    """Livres de la bibliothèque virtuelle associés à un livre de la base.

    Lève DonneesIndisponiblesError en cas de panne : le plugin garde alors ses
    données, alors qu'une liste vide les remplacerait.
    """
    scores = {
        score["livre_oid"]: score
        for score in recommandations.calculer_scores(min_critiques_per_livre=1)
    }
    livres = []
    for association in matching.associations():
        score = scores.get(association["mongo_livre_id"], {})
        livres.append(
            {
                "calibre_id": association["calibre_id"],
                "livre_id": association["mongo_livre_id"],
                "url_babelio": association["url_babelio"],
                "score": score.get("score_hybride"),
                "masque_moyenne": score.get("masque_mean"),
                "nb_critiques": score.get("masque_count"),
            }
        )
    return livres
