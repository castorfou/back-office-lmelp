"""POST /api/babelio/cookie envoyé par le relai du cookie Babelio (Issue #527).

Voir docs/adr/0004-cookie-babelio-relaye-par-une-extension-firefox.md : le
relai renvoie le cookie toutes les 10 minutes, ce qui ne doit ni lever un
blocage de Babelio, ni faire croire que le cookie a été collé à la main.
"""

from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from back_office_lmelp.app import app
from back_office_lmelp.services.babelio_service import (
    CIRCUIT_REASON_CAPTCHA,
    CIRCUIT_REASON_CONNECT_TIMEOUT,
    BabelioBlockedError,
    BabelioConnectTimeoutError,
    BabelioResponse,
    babelio_service,
)


SESSION = "PHPSESSID=sess1; id_user=508; bbac=abc"
NEW_SESSION = "PHPSESSID=sess1; id_user=508; bbac=def"
CAPTCHA_BODY = "Vérification de sécurité".encode()


@pytest.fixture(autouse=True)
def _clean_service(monkeypatch):
    monkeypatch.setattr(babelio_service, "min_interval", 0)
    monkeypatch.setattr(babelio_service, "cache_service", None)
    babelio_service.set_cookie(None)
    babelio_service._circuit_open = False
    yield
    babelio_service.set_cookie(None)
    babelio_service._circuit_open = False


@pytest.fixture
def client():
    return TestClient(app)


def _send_cookie(client, cookie=SESSION, **extra):
    return client.post("/api/babelio/cookie", json={"cookie": cookie, **extra})


async def _babelio_refuses(monkeypatch, body=b"Acces refuse"):
    monkeypatch.setattr(
        babelio_service,
        "_send",
        AsyncMock(return_value=BabelioResponse(403, body)),
    )
    with pytest.raises(BabelioBlockedError):
        await babelio_service._fetch_page("https://www.babelio.com/livres/Test/1")


def _status(client):
    return client.get("/api/babelio/status").json()


def test_status_tells_that_cookie_comes_from_relay(client):
    _send_cookie(client, source="relay")

    assert _status(client)["cookie_source"] == "relay"


def test_pasted_cookie_has_no_source(client):
    _send_cookie(client, source="relay")
    _send_cookie(client)

    assert _status(client)["cookie_source"] is None


@pytest.mark.asyncio
@pytest.mark.parametrize("body", [b"Acces refuse", CAPTCHA_BODY])
async def test_same_session_does_not_close_circuit_opened_by_403(
    client, monkeypatch, body
):
    _send_cookie(client, source="relay")
    await _babelio_refuses(monkeypatch, body)

    response = _send_cookie(client, SESSION + "; _ga=GA1.2.999", source="relay")

    assert response.json()["circuit_open"] is True
    assert _status(client)["circuit_open"] is True
    assert _status(client)["cookie_active"] is True


@pytest.mark.asyncio
async def test_clearing_then_resending_same_session_keeps_circuit_open(
    client, monkeypatch
):
    _send_cookie(client)
    await _babelio_refuses(monkeypatch)
    client.delete("/api/babelio/cookie")

    _send_cookie(client, source="relay")

    assert _status(client)["circuit_open"] is True


@pytest.mark.asyncio
async def test_new_session_closes_circuit(client, monkeypatch):
    _send_cookie(client, source="relay")
    await _babelio_refuses(monkeypatch, CAPTCHA_BODY)
    assert _status(client)["circuit_reason"] == CIRCUIT_REASON_CAPTCHA

    response = _send_cookie(client, NEW_SESSION, source="relay")

    assert response.json()["circuit_open"] is False
    assert response.json()["circuit_reason"] is None


@pytest.mark.asyncio
async def test_same_session_still_closes_connect_timeout_circuit(client, monkeypatch):
    _send_cookie(client)
    monkeypatch.setattr(
        babelio_service, "_send", AsyncMock(side_effect=BabelioConnectTimeoutError())
    )
    with pytest.raises(BabelioConnectTimeoutError):
        await babelio_service._fetch_page("https://www.babelio.com/livres/Test/1")
    assert _status(client)["circuit_reason"] == CIRCUIT_REASON_CONNECT_TIMEOUT

    _send_cookie(client)

    assert _status(client)["circuit_open"] is False
