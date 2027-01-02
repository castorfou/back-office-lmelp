"""Joue essai(gui, observer) du scénario ; chaque yield attend ce nombre de secondes."""

import json
import os
import runpy
import traceback

from calibre.gui2.actions import InterfaceAction
from qt.core import QTimer


class ActionPilote(InterfaceAction):
    name = "pilote-lmelp"
    action_spec = ("pilote-lmelp", None, None, None)

    def initialization_complete(self):
        self.vu = {}
        essai = runpy.run_path(os.environ["LMELP_SCENARIO"])["essai"]
        self.etapes = essai(self.gui, self.vu.__setitem__)
        QTimer.singleShot(0, self.avancer)

    def avancer(self):
        try:
            attente = next(self.etapes, None)
            if attente is None:  # fini
                vu = json.dumps(self.vu)
                with open(os.environ["LMELP_OBSERVATIONS"], "w") as f:
                    f.write(vu)
                self.quitter()
                return
        except Exception:
            traceback.print_exc()
            self.gui.quit()
        else:
            QTimer.singleShot(int(attente * 1000), self.avancer)

    def quitter(self):
        # Calibre met un instant à marquer une tâche finie ; d'ici là, il demanderait
        # s'il faut vraiment quitter
        if self.gui.job_manager.has_jobs():
            QTimer.singleShot(100, self.quitter)
        else:
            self.gui.quit()
