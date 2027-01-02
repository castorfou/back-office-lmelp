"""lmelp met longtemps à répondre : Calibre reste-t-il utilisable ?"""

import time


def essai(gui, observer):
    from qt.core import QTimer

    action = gui.iactions["lmelp"]
    yield 1  # le chargement de la fenêtre, lui, peut bloquer un instant
    passages = [time.monotonic()]
    minuteur = QTimer(gui)
    minuteur.timeout.connect(lambda: passages.append(time.monotonic()))
    minuteur.start(50)
    while action.actualisation.en_cours:
        yield 0.1
    minuteur.stop()
    observer("duree", passages[-1] - passages[0])
    observer(
        "plus_long_blocage",
        max(b - a for a, b in zip(passages, passages[1:], strict=False)),
    )
    observer("menu", [entree.text() for entree in action.qaction.menu().actions()])
