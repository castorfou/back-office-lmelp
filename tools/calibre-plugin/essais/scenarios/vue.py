"""Entrer dans la vue, s'en servir, la quitter : tout doit être comme avant."""


def essai(gui, observer):
    from calibre_plugins.lmelp.adaptateur import recommandations
    from calibre_plugins.pilote_lmelp.outils import (
        bouton,
        dates_de_modification,
        entree,
        fin_de_l_appel,
        photo,
    )

    yield from fin_de_l_appel(gui.iactions["lmelp"])
    vue = gui.library_view
    entete = vue.column_header
    entete.setSectionHidden(vue.column_map.index("series"), True)
    entete.setSectionHidden(vue.column_map.index("#lmelp_score"), True)
    entete.resizeSection(vue.column_map.index("title"), 123)
    entete.moveSection(entete.visualIndex(vue.column_map.index("tags")), 1)
    vue.multisort(
        [("authors", False), ("tags", True), ("size", True), ("title", False)]
    )
    gui.current_db.set_marked_ids({2: "à moi"})
    gui.search.set_search_string("title:récit")
    vue.select_rows([14])
    yield 0.2
    observer("avant", photo(gui))
    observer("dates_avant", dates_de_modification(gui))

    entree(gui, "Mes recommandations").trigger()
    yield 0.2
    observer("entree", photo(gui))

    bouton(gui, "Inclure un seul critique").click()
    yield 0.2
    observer("un_seul_critique", photo(gui))
    bouton(gui, "Inclure un seul critique").click()
    yield 0.2
    observer("decochee", photo(gui))

    pages = []
    recommandations.open_url = lambda url: pages.append(url.toString())
    vue.select_rows([9])
    bouton(gui, "Fiche lmelp").click()
    observer("pages", pages)

    bouton(gui, "Quitter la vue").click()
    yield 0.2
    observer("apres", photo(gui))
    observer("dates_apres", dates_de_modification(gui))
