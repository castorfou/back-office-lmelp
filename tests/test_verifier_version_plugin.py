"""Contrôle de CI : un plugin modifié doit augmenter sa version (Issue #559)."""

import subprocess
from pathlib import Path

import pytest

from scripts.verifier_version_plugin import PLUGIN, verifier


class Depot:
    def __init__(self, racine: Path) -> None:
        self.racine = racine
        self.git("init", "-q", "-b", "main")
        self.ecrire("README.md", "x")
        self.commiter()

    def git(self, *args: str) -> None:
        identite = ["-c", "user.name=test", "-c", "user.email=test@exemple.fr"]
        subprocess.run(["git", *identite, *args], cwd=self.racine, check=True)

    def ecrire(self, chemin: str, texte: str) -> None:
        fichier = self.racine / chemin
        fichier.parent.mkdir(parents=True, exist_ok=True)
        fichier.write_text(texte)

    def version(self, *numero: int) -> None:
        self.ecrire(f"{PLUGIN}/__init__.py", f"class P:\n    version = {numero}\n")

    def commiter(self) -> None:
        self.git("add", "-A")
        self.git("commit", "-q", "--no-verify", "-m", "x")


@pytest.fixture
def depot(tmp_path: Path) -> Depot:
    """Branche de travail partie d'un `main` où le plugin est en 0.9.0."""
    depot = Depot(tmp_path)
    depot.version(0, 9, 0)
    depot.ecrire(f"{PLUGIN}/regles/a.py", "A = 1\n")
    depot.commiter()
    depot.git("checkout", "-q", "-b", "travail")
    return depot


def test_plugin_modifie_sans_nouvelle_version_refuse(depot: Depot) -> None:
    depot.ecrire(f"{PLUGIN}/regles/a.py", "A = 2\n")
    depot.commiter()

    erreur = verifier("main", depot.racine)

    assert erreur is not None
    assert "0.9.0" in erreur


def test_plugin_modifie_avec_une_version_plus_haute_accepte(depot: Depot) -> None:
    depot.ecrire(f"{PLUGIN}/regles/a.py", "A = 2\n")
    depot.version(0, 10, 0)  # plus haute que 0.9.0, mais pas en comparant du texte
    depot.commiter()

    assert verifier("main", depot.racine) is None


def test_version_baissee_refusee(depot: Depot) -> None:
    depot.version(0, 8, 9)
    depot.commiter()

    assert verifier("main", depot.racine) is not None


def test_fichier_supprime_sans_nouvelle_version_refuse(depot: Depot) -> None:
    (depot.racine / PLUGIN / "regles" / "a.py").unlink()
    depot.commiter()

    assert verifier("main", depot.racine) is not None


def test_plugin_inchange_accepte(depot: Depot) -> None:
    depot.ecrire("README.md", "y")
    depot.commiter()

    assert verifier("main", depot.racine) is None


def test_changement_fait_sur_main_pendant_ce_temps_ignore(depot: Depot) -> None:
    """`main` avance de son côté : la branche n'a rien changé au plugin."""
    depot.ecrire("README.md", "y")
    depot.commiter()
    depot.git("checkout", "-q", "main")
    depot.version(0, 9, 1)
    depot.commiter()
    depot.git("checkout", "-q", "travail")

    assert verifier("main", depot.racine) is None


def test_plugin_nouveau_accepte(tmp_path: Path) -> None:
    depot = Depot(tmp_path)
    depot.git("checkout", "-q", "-b", "travail")
    depot.version(0, 1, 0)
    depot.commiter()

    assert verifier("main", depot.racine) is None


def test_base_introuvable_signalee(depot: Depot) -> None:
    with pytest.raises(subprocess.CalledProcessError):
        verifier("origin/inconnue", depot.racine)
