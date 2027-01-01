# ruff: noqa
# PROTOTYPE jetable (ticket #552) : ne pas fusionner.
from calibre.customize import InterfaceActionBase


class LmelpMenage(InterfaceActionBase):
    name = "lmelp MENAGE PROTOTYPE"
    description = "PROTOTYPE : fenêtre « Ménage de la liseuse »"
    supported_platforms = ["linux", "windows", "osx"]
    author = "lmelp"
    version = (0, 0, 1)
    minimum_calibre_version = (9, 0, 0)
    actual_plugin = "calibre_plugins.lmelp_menage.ui:Menage"
