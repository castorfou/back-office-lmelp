"""Babelio abîme le « œ » (#531).

Sa recherche renvoie « c?ur ». Un livre en base porte aussi « c\\x9cur » : l'octet
Windows-1252 relu en Latin-1, caractère de contrôle invisible (« cur » à l'écran).
"""

import json
from unittest.mock import AsyncMock

import pytest

from back_office_lmelp.services.babelio_service import (
    BabelioResponse,
    BabelioService,
)
from back_office_lmelp.utils.text_utils import repair_babelio_text


@pytest.mark.asyncio
@pytest.mark.parametrize("babelio_oe", ["c?ur", "c\x9cur"])
async def test_verify_book_should_return_the_oe_ligature(babelio_oe):
    results = [
        {
            "titre": f"Au {babelio_oe} d'un été tout en or",
            "prenoms": "Claude",
            "nom": "Serre",
            "type": "livres",
            "url": "/livres/x/1",
        }
    ]
    service = BabelioService()
    service.cache_service = None
    service.min_interval = 0
    service._ensure_cookie_fresh = lambda: None
    # json.dumps échappe en \u009c : le décodage cp1252 du corps ne le voit pas
    service._send = AsyncMock(
        return_value=BabelioResponse(200, json.dumps(results).encode("cp1252"))
    )
    service.fetch_publisher_from_url = AsyncMock(return_value=None)
    service.fetch_author_url_from_page = AsyncMock(return_value=None)

    result = await service.verify_book("Au cœur d'un été tout en or", "Claude Serre")

    assert result["babelio_suggestion_title"] == "Au cœur d'un été tout en or"


@pytest.mark.parametrize(
    "text,expected",
    [
        ("Au c\x9cur", "Au cœur"),
        ("\x8cuvres", "Œuvres"),
        ("L\x92été", "L’été"),
        ("Qu?on \x96 enfin", "Qu’on – enfin"),
        # Octet sans caractère Windows-1252 : laissé tel quel
        ("a\x81b", "a\x81b"),
        ("Déjà l'œuvre ?", "Déjà l'œuvre ?"),
        # « ? » à la place du œ
        ("Le C?ur cousu", "Le Cœur cousu"),
        ("Ma s?ur, mes s?urs", "Ma sœur, mes sœurs"),
        ("Le n?ud de vipères", "Le nœud de vipères"),
        ("Un v?u, un b?uf", "Un vœu, un bœuf"),
        ("L??uvre au noir", "L’œuvre au noir"),
        ("Qui ? Une ?uvre", "Qui ? Une œuvre"),
        # Vrai point d'interrogation
        ("C'est un sac?Un autre", "C'est un sac?Un autre"),
    ],
)
def test_repair_babelio_text(text, expected):
    assert repair_babelio_text(text) == expected
