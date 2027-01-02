"""Lance un vrai Calibre, sans écran, sur une bibliothèque factice."""

import io
import json
import os
import re
import signal
import socket
import subprocess
import zipfile
from pathlib import Path

from back_office_lmelp.services import plugin_calibre_service


ICI = Path(__file__).parent


class EchecCalibreError(AssertionError):
    """Calibre ou le plugin a échoué ; le message contient la sortie de Calibre."""


def _refuser_un_calibre_ouvert() -> None:
    """Calibre n'accepte qu'une fenêtre à la fois, par un verrou propre à l'utilisateur."""
    with socket.socket(socket.AF_UNIX) as verrou:
        try:
            verrou.bind(f"\0calibre-singleinstance-{os.geteuid()}-GUI")
        except OSError as e:
            raise EchecCalibreError(
                "Un Calibre est déjà ouvert : fermez-le avant l'essai"
            ) from e


class Banc:
    def __init__(self, dossier: Path, adresse: str) -> None:
        self.dossier = dossier
        self.plugin = plugin_calibre_service.construire_zip(adresse)

    def modifier_le_plugin(self, fichier: str, avant: str, apres: str) -> None:
        """Casse le plugin exprès, pour vérifier que le banc le voit."""
        tampon = io.BytesIO()
        with (
            zipfile.ZipFile(io.BytesIO(self.plugin)) as source,
            zipfile.ZipFile(tampon, "w") as copie,
        ):
            for nom in source.namelist():
                contenu = source.read(nom)
                if nom == fichier:
                    assert avant in contenu.decode(), f"{avant!r} absent de {nom}"
                    contenu = contenu.decode().replace(avant, apres, 1).encode()
                copie.writestr(nom, contenu)
        self.plugin = tampon.getvalue()

    def lancer(
        self, scenario: str, delai: float = 90, avec_colonnes: bool = True
    ) -> dict:
        """Joue le scénario et renvoie ce qu'il a observé.

        Le premier lancement crée la bibliothèque et installe le plugin ; les suivants
        rouvrent le même Calibre. `avec_colonnes` : celles de la vue existent déjà.
        """
        _refuser_un_calibre_ouvert()
        bibliotheque = self.dossier / "bibliotheque"
        if not bibliotheque.exists():
            self._preparer(bibliotheque, avec_colonnes, delai)
        observations = self.dossier / "observations.json"
        observations.unlink(missing_ok=True)
        sortie = self._calibre(
            ["-g", "--", "--with-library", bibliotheque],
            delai,
            LMELP_SCENARIO=str(ICI / "scenarios" / f"{scenario}.py"),
            LMELP_OBSERVATIONS=str(observations),
        )
        if not observations.exists():
            raise EchecCalibreError(f"Scénario non terminé\n{sortie}")
        return json.loads(observations.read_text())

    def _preparer(self, bibliotheque: Path, avec_colonnes: bool, delai: float) -> None:
        zip_lmelp = self.dossier / "lmelp.zip"
        zip_lmelp.write_bytes(self.plugin)
        zip_pilote = self.dossier / "pilote.zip"
        with zipfile.ZipFile(zip_pilote, "w") as archive:
            for fichier in (ICI / "pilote").iterdir():
                if fichier.is_file():
                    archive.write(fichier, fichier.name)

        bibliotheque.mkdir()
        colonnes = "avec-colonnes" if avec_colonnes else "sans-colonnes"
        self._calibre(
            [
                *("-e", ICI / "preparation.py", ICI, bibliotheque, colonnes),
                *(zip_lmelp, zip_pilote),
            ],
            delai,
        )

    def _environnement(self) -> dict[str, str]:
        # Le canal qui transmet un lancement au Calibre déjà ouvert porte ce nom : à
        # part, il ne peut pas mener à la vraie bibliothèque.
        utilisateur = f"essai-{self.dossier.name}"
        garde = {
            nom: valeur
            for nom, valeur in os.environ.items()
            if nom in ("PATH", "TMPDIR")
        }
        return garde | {
            "HOME": str(self.dossier),
            "USER": utilisateur,
            "LOGNAME": utilisateur,
            "LANG": "C.UTF-8",
            "CALIBRE_CONFIG_DIRECTORY": str(self.dossier / "reglages"),
            "CALIBRE_CACHE_DIRECTORY": str(self.dossier / "cache"),
            "CALIBRE_OVERRIDE_LANG": "fr",
            "QT_QPA_PLATFORM": "xcb",
            "QTWEBENGINE_DISABLE_SANDBOX": "1",
        }

    def _calibre(self, arguments: list, delai: float, **variables: str) -> str:
        executable = os.environ.get("CALIBRE_DEBUG")
        if not executable:
            raise EchecCalibreError(
                "CALIBRE_DEBUG doit donner le chemin de calibre-debug "
                "(voir docs/dev/plugin-calibre.md)"
            )
        processus = subprocess.Popen(
            ["xvfb-run", "-a", executable, *map(str, arguments)],
            env=self._environnement() | variables,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            errors="replace",
            start_new_session=True,
        )
        try:
            sortie, _ = processus.communicate(timeout=delai)
        except subprocess.TimeoutExpired:
            os.killpg(processus.pid, signal.SIGKILL)
            sortie, _ = processus.communicate()
            raise EchecCalibreError(
                f"Calibre toujours ouvert après {delai} s\n{sortie}"
            ) from None
        if processus.returncode != 0:
            raise EchecCalibreError(f"Code {processus.returncode}\n{sortie}")
        # Après une erreur d'un plugin, Calibre continue et rend le code 0. En retrait,
        # c'est le journal d'une tâche échouée : une panne de lmelp, par exemple.
        if re.search(r"^Traceback \(most recent call last\)", sortie, re.MULTILINE):
            raise EchecCalibreError(f"Erreur Python dans Calibre\n{sortie}")
        return sortie
