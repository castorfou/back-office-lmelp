"""Le banc voit les pannes : Calibre, lui, continue et rend le code 0 (Issue #560)."""

import os
import socket
import subprocess
import time

import pytest
from banc import EchecCalibreError


@pytest.mark.parametrize(
    ("fichier", "avant", "apres"),
    [
        pytest.param(
            "adaptateur/action.py",
            "def genesis(self):\n",
            'def genesis(self):\n        raise RuntimeError("panne voulue")\n',
            id="au demarrage du bouton",
        ),
        pytest.param(
            "adaptateur/reglages.py",
            "import json\n",
            'import json\nraise RuntimeError("panne voulue")\n',
            id="a l'import",
        ),
    ],
)
def test_une_erreur_python_du_plugin_fait_echouer_l_essai(
    calibre, fichier: str, avant: str, apres: str
) -> None:
    calibre.modifier_le_plugin(fichier, avant, apres)

    with pytest.raises(EchecCalibreError, match="panne voulue"):
        calibre.lancer("demarrage")


def test_un_calibre_deja_ouvert_est_signale_tout_de_suite(calibre) -> None:
    with socket.socket(socket.AF_UNIX) as verrou:
        verrou.bind(f"\0calibre-singleinstance-{os.geteuid()}-GUI")
        debut = time.monotonic()
        with pytest.raises(EchecCalibreError, match="déjà ouvert"):
            calibre.lancer("demarrage")

    assert time.monotonic() - debut < 5


def test_un_calibre_ferme_avant_la_fin_du_scenario_est_un_echec(calibre) -> None:
    with pytest.raises(EchecCalibreError, match="Scénario non terminé"):
        calibre.lancer("ferme_trop_tot")


def test_un_calibre_qui_ne_finit_pas_est_arrete(calibre) -> None:
    with pytest.raises(EchecCalibreError, match="toujours ouvert après 15 s"):
        calibre.lancer("sans_fin", delai=15)

    restants = subprocess.run(
        ["pgrep", "-af", str(calibre.dossier)], capture_output=True, text=True
    ).stdout
    assert restants == ""
