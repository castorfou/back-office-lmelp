"""Ce qui fait quitter la vue, ou la fait recalculer."""


def essai(gui, observer):
    from calibre.gui2 import config, gprefs
    from calibre_plugins.pilote_lmelp.outils import (
        entree,
        fin_de_l_appel,
        photo,
    )

    yield from fin_de_l_appel(gui.iactions["lmelp"])
    basculer = entree(gui, "Mes recommandations").trigger

    # Une recherche, avec le mode « surligner les résultats »
    config["highlight_search_matches"] = True
    gui.set_highlight_only_button_icon()
    gui.library_view.select_rows([5])
    observer("avant", photo(gui))
    basculer()
    yield 0.2
    observer("surlignage", photo(gui))
    gui.search.set_search_string("title:phare")
    yield 0.2
    observer("recherche", photo(gui))
    config["highlight_search_matches"] = False
    gui.set_highlight_only_button_icon()
    gui.search.set_search_string("")

    # Une bibliothèque virtuelle
    gui.current_db.new_api.set_pref(
        "virtual_libraries", {"Courte": "id:<12", "Vide": "id:3"}
    )
    basculer()
    gui.apply_virtual_library("Courte")
    yield 0.2
    observer("bibliotheque_virtuelle", photo(gui))
    gprefs["keep_search_when_switching_vl"] = True
    basculer()
    yield 0.2
    observer("dans_la_courte", photo(gui))
    gui.apply_virtual_library("Vide")
    yield 0.2
    observer("dans_la_vide", photo(gui))
    gui.apply_virtual_library("")
    yield 0.2
    observer("dans_toute_la_bibliotheque", photo(gui))

    # Le contenu de la liseuse
    gui.location_selected("main")
    observer("grisee", not entree(gui, "Mes recommandations").isEnabled())
    observer("liseuse", photo(gui))
    gui.location_selected("library")
    observer("retour", photo(gui))
    basculer()
