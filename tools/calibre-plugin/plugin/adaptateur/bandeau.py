"""Bandeau affiché au-dessus de la liste pendant la vue « Mes recommandations »."""

from qt.core import QCheckBox, QFrame, QHBoxLayout, QLabel, QToolButton


class Bandeau(QFrame):
    """`actions` : (libellé, fonction) de chaque bouton."""

    def __init__(self, gui, au_choix, actions):
        super().__init__(gui)
        self.setFrameShape(QFrame.Shape.StyledPanel)
        ligne = QHBoxLayout(self)
        ligne.setContentsMargins(8, 3, 8, 3)
        self.texte = QLabel(self)
        ligne.addWidget(self.texte, 1)
        self.coche = QCheckBox("Inclure un seul critique", self)
        self.coche.clicked.connect(au_choix)
        ligne.addWidget(self.coche)
        self.boutons = []
        for libelle, fonction in actions:
            bouton = QToolButton(self)
            bouton.setText(libelle)
            # clicked transmet un booléen, que ces fonctions n'attendent pas
            bouton.clicked.connect(lambda _=False, fonction=fonction: fonction())
            ligne.addWidget(bouton)
            self.boutons.append(bouton)
        # Entre les onglets de bibliothèques virtuelles et la liste
        fenetre = gui.centralwidget.layout()
        fenetre.insertWidget(fenetre.indexOf(gui.layout_container), self)
