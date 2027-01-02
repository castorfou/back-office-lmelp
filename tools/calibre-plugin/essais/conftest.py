"""Essais dans un vrai Calibre, hors de la suite habituelle (docs/dev/plugin-calibre.md)."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from banc import Banc
from faux_lmelp import FauxLmelp


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for essai in items:  # le défaut du projet (15 s) est trop court pour Calibre
        essai.add_marker(pytest.mark.timeout(240))


@pytest.fixture
def lmelp() -> Iterator[FauxLmelp]:
    faux = FauxLmelp()
    yield faux
    faux.arreter()


@pytest.fixture
def calibre(tmp_path: Path, lmelp: FauxLmelp) -> Banc:
    return Banc(tmp_path, lmelp.adresse)
