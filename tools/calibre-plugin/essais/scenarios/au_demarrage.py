"""Ce que montre Calibre en s'ouvrant."""


def essai(gui, observer):
    from calibre_plugins.pilote_lmelp.outils import photo

    yield 0.5
    observer("liste", photo(gui))
