"""Pastille de Livres et Auteurs : un livre du résumé absent du cache n'est pas traité.

Émission du 06/09/2026 : « Un autre pareil » avait été retiré du cache (bouton 🗑️)
avant l'existence du registre `livres_ecartes`. Livres et Auteurs le rajoutait à la
liste comme livre non traité, mais la pastille restait verte : elle ne regardait que
le cache.
"""

from datetime import datetime
from unittest.mock import patch

import pytest
from bson import ObjectId
from httpx import ASGITransport, AsyncClient

from back_office_lmelp.app import app


EPISODE_OID = "6a9d98080653c80b881510be"  # pragma: allowlist secret

RESUME = """## 1. LIVRES DISCUTÉS AU PROGRAMME

| Auteur | Titre | Éditeur | Avis détaillés des critiques | Note moyenne | Nb critiques | Coup de cœur | Chef d'œuvre |
|--------|-------|---------|------------------------------|--------------|-------------|-------------|-------------|
| Lucie Rico | Mais que fait ce sang sur le pull de Jennifer ? | POL | **Arnaud Viviant**: J'ai adoré. Note: 9 | 9.0 | 1 | | |
| Lucie Rico | Un autre pareil | POL | **Mentionné uniquement dans l'introduction, pas discuté par plusieurs critiques.** |  |  |  |  |

## 2. COUPS DE CŒUR DES CRITIQUES

| Auteur | Titre | Éditeur | Critique | Note | Commentaire |
|--------|-------|---------|----------|------|-------------|
| Derf Backderf | Les Dissidents | Ça et là | (Animateur, nom non précisé) | 8 | BD documentaire |
"""


def _cache(titre, auteur):
    return {
        "_id": ObjectId(),
        "episode_oid": EPISODE_OID,
        "auteur": auteur,
        "titre": titre,
        "status": "mongo",
        "book_id": ObjectId(),
    }


CACHE_SANS_FANTOME = [
    _cache("Mais que fait ce sang sur le pull de Jennifer ?", "Lucie Rico"),
    _cache("Les Dissidents", "Derf Backderf"),
]


async def _episode(avis_critique, cache):
    episode = {
        "_id": EPISODE_OID,
        "date": datetime(2026, 9, 6, 8, 12, 40),
        "titre": "Haenel, Bellanger, Rico, Kasischke, Joncour",
        "titre_corrige": None,
    }
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        with (
            patch(
                "back_office_lmelp.app.memory_guard.check_memory_limit",
                return_value=None,
            ),
            patch(
                "back_office_lmelp.app.mongodb_service.get_all_critical_reviews",
                return_value=[avis_critique],
            ),
            patch(
                "back_office_lmelp.app.mongodb_service.get_episodes_by_ids",
                side_effect=lambda ids, ep=episode: dict.fromkeys(ids, ep),
            ),
            patch(
                "back_office_lmelp.app.livres_auteurs_cache_service.get_books_by_episode_oids",
                side_effect=lambda oids, b=cache: dict.fromkeys(oids, b),
            ),
        ):
            response = await client.get("/api/episodes-with-reviews")
    assert response.status_code == 200
    return response.json()[0]


def _avis(**champs):
    return {"_id": ObjectId(), "episode_oid": EPISODE_OID, "summary": RESUME, **champs}


@pytest.mark.asyncio
async def test_un_livre_du_resume_absent_du_cache_rend_l_episode_incomplet():
    episode = await _episode(_avis(), CACHE_SANS_FANTOME)

    assert episode["has_incomplete_books"] is True


@pytest.mark.asyncio
async def test_un_titre_ecarte_ne_rend_pas_l_episode_incomplet():
    avis = _avis(
        livres_ecartes=[
            {
                "titre": "Un autre pareil",
                "auteur": "Lucie Rico",
                "ecarte_le": datetime(2026, 12, 3),
            }
        ]
    )

    episode = await _episode(avis, CACHE_SANS_FANTOME)

    assert episode["has_incomplete_books"] is False


@pytest.mark.asyncio
async def test_un_titre_du_cache_qui_differe_du_resume_ne_rend_pas_incomplet():
    # cache complet (autant d'entrées que de livres) : un titre corrigé n'est pas
    # un livre manquant
    cache = [
        *CACHE_SANS_FANTOME,
        _cache("Un autre, pareil", "Lucie Rico"),
    ]
    cache[2]["titre"] = "Autre titre validé"

    episode = await _episode(_avis(), cache)

    assert episode["has_incomplete_books"] is False
