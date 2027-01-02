"""Plugin d'essai : joue un scénario dans Calibre, puis ferme Calibre."""

from calibre.customize import InterfaceActionBase


class Pilote(InterfaceActionBase):
    name = "pilote-lmelp"
    version = (1, 0, 0)
    actual_plugin = "calibre_plugins.pilote_lmelp.action:ActionPilote"
