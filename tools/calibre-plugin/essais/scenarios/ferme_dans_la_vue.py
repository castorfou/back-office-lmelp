"""Calibre se ferme alors que la vue est ouverte."""


def essai(gui, observer):
    from calibre_plugins.pilote_lmelp.outils import entree, fin_de_l_appel, photo

    yield from fin_de_l_appel(gui.iactions["lmelp"])
    vue = gui.library_view
    vue.column_header.resizeSection(vue.column_map.index("title"), 123)
    vue.multisort([("size", True), ("title", False)])
    observer("avant", photo(gui))
    entree(gui, "Mes recommandations").trigger()
    yield 0.2
    observer("entree", photo(gui))
