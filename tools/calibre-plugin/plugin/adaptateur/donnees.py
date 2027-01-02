"""Livres et scores de lmelp : les demander sans figer Calibre, et les garder."""

import time
from urllib.request import urlopen

from calibre.gui2 import Dispatcher
from calibre.gui2.threaded_jobs import ThreadedJob
from calibre_plugins.lmelp.adaptateur.reglages import reglages
from calibre_plugins.lmelp.regles import donnees as regles


CHEMIN = "/api/applis/plugin-calibre/livres"
ATTENTE = 30  # secondes sans aucune nouvelle de lmelp


def telecharger(adresse, abort=None, log=None, notifications=None):
    """Exécuté hors de l'interface ; les trois derniers arguments viennent de Calibre."""
    with urlopen(adresse + CHEMIN, timeout=ATTENTE) as reponse:
        return regles.lire_reponse(reponse.read())


class Actualisation:
    """Un appel à lmelp à la fois. `au_changement()` : l'état est à réafficher."""

    def __init__(self, gui, au_changement):
        self.gui = gui
        self.au_changement = au_changement
        self.en_cours = False
        self.panne = None
        self.adresse = None  # celle du dernier appel
        # Calibre ne garde pas ce relai vers le fil de l'interface : à nous de le faire
        self.relai = Dispatcher(self.recue)

    @property
    def etat(self):
        donnees = reglages["donnees"]
        return regles.etat(
            reglages["adresse"],
            donnees["recus_le"] if donnees else None,
            self.en_cours,
            self.panne,
        )

    def lancer(self):
        if self.en_cours:
            return
        self.adresse = reglages["adresse"]
        self.panne = None
        if self.adresse:
            self.en_cours = True
            tache = ThreadedJob(
                "lmelp",
                "Scores lmelp",
                telecharger,
                (self.adresse,),
                {},
                self.relai,
                # Calibre ne prévient pas d'une tâche arrêtée à la main
                killable=False,
            )
            self.gui.job_manager.run_threaded_job(tache)
        self.au_changement()

    def suivre_l_adresse(self):
        """Après les réglages : rien si l'adresse n'a pas changé."""
        if reglages["adresse"] != self.adresse:
            self.lancer()

    def recue(self, tache):
        self.en_cours = False
        if reglages["adresse"] != self.adresse:  # changée pendant l'appel
            self.lancer()
            return
        if tache.failed:
            self.panne = regles.panne(tache.exception)
        else:
            # Une seule écriture : la date reste toujours celle de ces livres
            reglages["donnees"] = {"recus_le": time.time(), "livres": tache.result}
        self.au_changement()
