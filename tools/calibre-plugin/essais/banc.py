"""Lance un vrai Calibre, sans écran, sur une bibliothèque factice."""

import io
import json
import os
import signal
import socket
import subprocess
import zipfile
from pathlib import Path

from back_office_lmelp.services import plugin_calibre_service


ICI = Path(__file__).parent
ADRESSE = "https://lmelp.exemple.fr"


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
    def __init__(self, dossier: Path) -> None:
        self.dossier = dossier
        self.plugin = plugin_calibre_service.construire_zip(ADRESSE)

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

    def lancer(self, scenario: str, delai: float = 90) -> dict:
        """Installe le plugin, joue le scénario et renvoie ce qu'il a observé."""
        _refuser_un_calibre_ouvert()
        zip_lmelp = self.dossier / "lmelp.zip"
        zip_lmelp.write_bytes(self.plugin)
        zip_pilote = self.dossier / "pilote.zip"
        with zipfile.ZipFile(zip_pilote, "w") as archive:
            for fichier in (ICI / "pilote").iterdir():
                if fichier.is_file():
                    archive.write(fichier, fichier.name)

        bibliotheque = self.dossier / "bibliotheque"
        bibliotheque.mkdir()
        self._calibre(
            ["-e", ICI / "preparation.py", bibliotheque, zip_lmelp, zip_pilote], delai
        )
        observations = self.dossier / "observations.json"
        sortie = self._calibre(
            ["-g", "--", "--with-library", bibliotheque],
            delai,
            LMELP_SCENARIO=str(ICI / "scenarios" / f"{scenario}.py"),
            LMELP_OBSERVATIONS=str(observations),
        )
        if not observations.exists():
            raise EchecCalibreError(f"Scénario non terminé\n{sortie}")
        return json.loads(observations.read_text())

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
        # Après une erreur d'un plugin, Calibre continue et rend le code 0
        if "Traceback (most recent call last)" in sortie:
            raise EchecCalibreError(f"Erreur Python dans Calibre\n{sortie}")
        return sortie
