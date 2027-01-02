"""Calibre s'ouvre : que trouve-t-on du plugin ?"""


def essai(gui, observer):
    yield 1
    action = gui.iactions.get("lmelp")
    observer(
        "plugin",
        {
            "installe": action is not None,
            "icone": action is not None and not action.qaction.icon().isNull(),
        },
    )
    observer("menu", [entree.text() for entree in action.qaction.menu().actions()])
    observer("livres", len(gui.current_db.new_api.all_book_ids()))

    from calibre_plugins.lmelp.adaptateur.reglages import reglages

    observer("adresse", reglages["adresse"])
