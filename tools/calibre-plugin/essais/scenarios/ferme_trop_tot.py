"""Calibre se ferme avant la fin du scénario, pour vérifier que le banc le voit."""


def essai(gui, observer):
    yield 0
    gui.quit()
    yield 3600
