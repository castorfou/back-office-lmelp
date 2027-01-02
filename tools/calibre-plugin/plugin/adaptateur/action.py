"""Bouton « lmelp » de la barre d'outils et son menu."""

from calibre.gui2.actions import InterfaceAction
from calibre_plugins.lmelp.adaptateur.reglages import reprendre_l_adresse_du_zip
from qt.core import QMenu, QToolButton


class ActionLmelp(InterfaceAction):
    name = "lmelp"
    action_spec = ("lmelp", None, "Le Masque et la Plume dans Calibre", ())
    popup_type = QToolButton.ToolButtonPopupMode.InstantPopup
    action_add_menu = True

    def genesis(self):
        reprendre_l_adresse_du_zip()
        # get_icons : fourni par Calibre à chaque module d'un plugin
        self.qaction.setIcon(get_icons("images/lmelp.png", "lmelp"))  # noqa: F821
        self.menu = QMenu(self.gui)
        self.create_menu_action(
            self.menu, "lmelp-reglages", "Réglages…", triggered=self.ouvrir_les_reglages
        )
        self.qaction.setMenu(self.menu)

    def ouvrir_les_reglages(self):
        self.interface_action_base_plugin.do_user_config(self.gui)
