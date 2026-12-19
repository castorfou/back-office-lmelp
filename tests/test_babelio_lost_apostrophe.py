"""Babelio renvoie parfois « ? » à la place de l'apostrophe typographique (#488)."""

import json
from unittest.mock import AsyncMock

import pytest

from back_office_lmelp.services.babelio_service import (
    BabelioResponse,
    BabelioService,
)
from back_office_lmelp.utils.text_utils import restore_lost_apostrophes


def _service_answering(body: str) -> BabelioService:
    """Service dont la seule sortie HTTP renvoie `body`, encodé comme Babelio."""
    service = BabelioService()
    service.cache_service = None
    service.min_interval = 0
    service._ensure_cookie_fresh = lambda: None  # type: ignore[method-assign]
    service._send = AsyncMock(return_value=BabelioResponse(200, body.encode("cp1252")))  # type: ignore[method-assign]
    return service


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "our_title,prenoms,nom,babelio_title,expected",
    [
        (
            "Du temps qu’on existait",
            "Marien",
            "Defalvard",
            "Du temps qu?on existait",
            "Du temps qu’on existait",
        ),
        (
            "L’équation africaine",
            "Yasmina",
            "Khadra",
            "L?Équation africaine",
            "L’Équation africaine",
        ),
    ],
)
async def test_verify_book_should_restore_the_apostrophe_lost_by_babelio(
    our_title, prenoms, nom, babelio_title, expected
):
    results = [
        {
            "titre": babelio_title,
            "prenoms": prenoms,
            "nom": nom,
            "type": "livres",
            "url": "/livres/x/1",
        }
    ]
    service = _service_answering(json.dumps(results))
    service.fetch_publisher_from_url = AsyncMock(return_value=None)
    service.fetch_author_url_from_page = AsyncMock(return_value=None)

    result = await service.verify_book(our_title, f"{prenoms} {nom}")

    assert result["babelio_suggestion_title"] == expected
    assert result["babelio_data"]["titre"] == expected


@pytest.mark.asyncio
async def test_title_read_from_a_book_page_should_restore_the_apostrophe():
    service = _service_answering("<html><h1>Du temps qu?on existait</h1></html>")

    title = await service.fetch_full_title_from_url(
        "https://www.babelio.com/livres/Defalvard-Du-temps-quon-existait/281134"
    )

    assert title == "Du temps qu’on existait"


@pytest.mark.parametrize(
    "text,expected",
    [
        ("L?Équation africaine", "L’Équation africaine"),
        ("Aujourd?hui", "Aujourd’hui"),
        ("Jusqu?à l?aube, j?ai ri", "Jusqu’à l’aube, j’ai ri"),
        # Vrais points d'interrogation
        ("Qui a tué mon père ?", "Qui a tué mon père ?"),
        ("Où vas-tu?", "Où vas-tu?"),
        ("Où on va, papa?On verra", "Où on va, papa?On verra"),
        # « ? » à la place d'un œ perdu : pas une apostrophe (voir repair_babelio_text)
        ("Le c?ur cousu", "Le c?ur cousu"),
        ("Ma s?ur", "Ma s?ur"),
    ],
)
def test_restore_lost_apostrophes(text, expected):
    assert restore_lost_apostrophes(text) == expected
