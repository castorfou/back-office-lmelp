# ruff: noqa
# PROTOTYPE jetable (ticket #550) : ne pas fusionner.
from calibre.customize import InterfaceActionBase


class LmelpProto(InterfaceActionBase):
    name = "lmelp PROTOTYPE"
    description = "PROTOTYPE : vue « Mes recommandations »"
    supported_platforms = ["linux", "windows", "osx"]
    author = "lmelp"
    version = (0, 0, 1)
    minimum_calibre_version = (9, 0, 0)
    actual_plugin = "calibre_plugins.lmelp_proto.ui:VueRecommandations"
