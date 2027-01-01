# ruff: noqa
# PROTOTYPE jetable (ticket #552) : trois formes du « Ménage de la liseuse », sur la copie
# créée par lancer.sh. La liseuse est un dossier ; la vraie Kindle est refusée.
import os
from datetime import datetime

from calibre.gui2 import error_dialog, open_url, question_dialog
from calibre.gui2.actions import InterfaceAction
from calibre.utils.config import JSONConfig
from calibre.utils.date import local_tz
from calibre_plugins.lmelp_menage.moteur import DEBUT, FIN, Moteur, absent
from qt.core import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QDate,
    QDateEdit,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QIcon,
    QLabel,
    QListWidget,
    QMenu,
    QPixmap,
    QPushButton,
    QScrollArea,
    Qt,
    QTableWidget,
    QTableWidgetItem,
    QTimer,
    QToolButton,
    QUrl,
    QVBoxLayout,
    QWidget,
)


prefs = JSONConfig("plugins/lmelp_menage")
prefs.defaults["variante"] = "A"
VARIANTES = {
    "A": "A - Assistant : une étape à la fois",
    "B": "B - Tableau : un livre par ligne, tout visible",
    "C": "C - Bandeau : les étapes filtrent la vraie liste",
}
ETAPES = (
    ("connecter", "Connecter"),
    ("verifier", "Vérifier"),
    ("ranger", "Ranger"),
    ("babelio", "Babelio"),
    ("supprimer", "Supprimer"),
    ("recharger", "Recharger"),
    ("suivi", "Suivi"),
)
AIDE = {
    "connecter": "Connecte la liseuse en premier : la connexion recopie la note et l'état de KOReader, et pourrait écraser une correction faite juste avant.",
    "verifier": "Les livres lus auxquels il manque quelque chose, et ceux en cours que tu aurais finis.",
    "ranger": "Pose « lu », retire « onkindle », vide le MD5.",
    "babelio": "Un livre à la fois : ouvre Babelio, recopie, puis confirme. Rien n'est envoyé à ta place.",
    "supprimer": "Les livres lus encore sur la liseuse.",
    "recharger": "Choisis tes prochaines lectures ; « onkindle » est posé tout seul après l'envoi.",
    "suivi": "Ce qui cloche encore entre Calibre et la liseuse.",
}


def vider(lay):
    while lay.count():
        it = lay.takeAt(0)
        if it.widget():
            it.widget().setParent(None)
        elif it.layout():
            vider(it.layout())


def bouton(texte, f, principal=False):
    b = QPushButton(texte)
    b.setAutoDefault(False)
    if principal:
        b.setStyleSheet("font-weight:bold")
    b.clicked.connect(lambda _=False: f())
    return b


def choix_note(m, i):
    c = QComboBox()
    c.addItem("—", 0)
    for n in range(1, 11):
        c.addItem("★" * (n // 2) + ("½" if n % 2 else ""), n)
    c.setCurrentIndex(m.val("rating", i) or 0)
    c.activated.connect(lambda k: m.ecrire("rating", {i: k or None}))
    return c


def choix_date(m, i, champ):
    vide = QDate(2000, 1, 1)
    e = QDateEdit()
    e.setCalendarPopup(True)
    e.setDisplayFormat("dd/MM/yyyy")
    e.setMinimumDate(vide)
    e.setSpecialValueText("absente")
    d = m.val(champ, i)
    if absent(d):
        e.setDate(vide)
    else:
        d = d.astimezone(local_tz)
        e.setDate(QDate(d.year, d.month, d.day))
    e.setKeyboardTracking(False)

    def change(q):
        m.ecrire(
            champ,
            {
                i: None
                if q == vide
                else datetime(q.year(), q.month(), q.day(), 12, tzinfo=local_tz)
            },
        )

    e.dateChanged.connect(change)
    return e


class Commun:
    """Les gestes qui demandent une confirmation ou ouvrent autre chose."""

    def fini(self, i):
        self.m.finir([i])

    def supprimer(self, ids):
        m = self.m
        if ids and question_dialog(
            self.gui,
            "Supprimer de la liseuse",
            f"Supprimer {len(ids)} livre(s) lu(s) de la liseuse ? Ils restent dans Calibre.",
            det_msg="\n".join(m.titre(i) for i in ids),
        ):
            m.supprimer(ids)

    def recommandations(self):
        a = self.gui.iactions.get("lmelp PROTOTYPE")
        if a is None:
            return error_dialog(
                self.gui,
                "PROTOTYPE",
                "Le prototype des recommandations n'est pas installé.",
                show=True,
            )
        if not a.active:
            a.entrer()

    def ouvrir(self, i):
        open_url(QUrl(self.m.fiche(i)["url"] or "https://www.babelio.com/"))

    def resume(self, i):
        f = self.m.fiche(i)
        return f"Note {f['note']} · lu du {f['debut']} au {f['fin']}"


# --- A : assistant -------------------------------------------------------
class Assistant(QDialog, Commun):
    def __init__(self, gui, m):
        QDialog.__init__(self, gui)
        self.gui, self.m, self.etape = gui, m, 0
        self.setWindowTitle("Ménage de la liseuse (PROTOTYPE A)")
        self.resize(900, 560)
        h = QHBoxLayout(self)
        self.liste = QListWidget()
        self.liste.setFixedWidth(190)
        self.liste.currentRowChanged.connect(self.aller)
        h.addWidget(self.liste)
        d = QVBoxLayout()
        h.addLayout(d, 1)
        self.titre, self.aide = QLabel(), QLabel()
        self.aide.setWordWrap(True)
        d.addWidget(self.titre)
        d.addWidget(self.aide)
        zone = QScrollArea()
        zone.setWidgetResizable(True)
        zone.setFrameShape(QFrame.Shape.NoFrame)
        w = QWidget()
        self.corps = QVBoxLayout(w)
        zone.setWidget(w)
        d.addWidget(zone, 1)
        bas = QHBoxLayout()
        d.addLayout(bas)
        self.prec = bouton(
            "Précédent", lambda: self.liste.setCurrentRow(self.etape - 1)
        )
        self.suiv = bouton("Suivant", self.suivant)
        bas.addWidget(self.prec)
        bas.addStretch(1)
        bas.addWidget(self.suiv)
        self.rafraichir()
        self.liste.setCurrentRow(1 if m.connectee() else 0)

    def suivant(self):
        if self.etape == len(ETAPES) - 1:
            self.close()
        else:
            self.liste.setCurrentRow(self.etape + 1)

    def aller(self, n):
        if n >= 0:
            self.etape = n
            self.page()

    def rafraichir(self):
        e = self.e = self.m.etat()
        self.liste.blockSignals(True)
        self.liste.clear()
        for cle, nom in ETAPES:
            self.liste.addItem(f"{pastille(e, cle)}  {nom}")
        self.liste.setCurrentRow(self.etape)
        self.liste.blockSignals(False)
        self.page()

    def carte(self, i, texte, *widgets):
        c = QFrame()
        c.setFrameShape(QFrame.Shape.StyledPanel)
        g = QGridLayout(c)
        g.addWidget(QLabel(f"<b>{self.m.titre(i)}</b><br>{texte}"), 0, 0)
        g.setColumnStretch(0, 1)
        for k, w in enumerate(widgets):
            g.addWidget(w, 0, k + 1)
        self.corps.addWidget(c)

    def page(self):
        vider(self.corps)
        cle, nom = ETAPES[self.etape]
        e, m = self.e, self.m
        self.titre.setText(f"<h2>{self.etape + 1}. {nom}</h2>")
        self.aide.setText(AIDE[cle])
        self.prec.setEnabled(self.etape > 0)
        self.suiv.setText("Terminer" if self.etape == len(ETAPES) - 1 else "Suivant")
        rien = QLabel("Rien à faire ici.")
        L = self.corps
        if cle == "connecter":
            L.addWidget(
                QLabel(
                    f"✓ Liseuse connectée, {len(e['sur'])} livres."
                    if e["connectee"]
                    else "Liseuse non connectée. Tu peux continuer sans elle : seules les étapes Supprimer, Recharger et Suivi en ont besoin."
                )
            )
        elif cle == "verifier":
            for i in m.trier(e["verifier"]):
                self.carte(
                    i,
                    "⚠ " + ", ".join(e["verifier"][i]),
                    QLabel("Note"),
                    choix_note(m, i),
                    QLabel("Début"),
                    choix_date(m, i, DEBUT),
                    QLabel("Fin"),
                    choix_date(m, i, FIN),
                )
            if e["en_cours"]:
                L.addWidget(QLabel("<b>En cours : en as-tu fini un ?</b>"))
            for i in m.trier(e["en_cours"]):
                self.carte(
                    i,
                    f"{100 * (m.val('#ko_progfloat', i) or 0):.0f} %",
                    bouton("Je l'ai fini", lambda i=i: self.fini(i)),
                )
            if not e["verifier"] and not e["en_cours"]:
                L.addWidget(rien)
        elif cle == "ranger":
            coches = []
            for i in m.trier(e["ranger"]):
                c = QCheckBox(
                    m.titre(i)
                    + (
                        "   ⚠ " + ", ".join(e["verifier"][i])
                        if i in e["verifier"]
                        else ""
                    )
                )
                c.setChecked(i not in e["verifier"])
                coches.append((i, c))
                L.addWidget(c)
            if coches:
                L.addWidget(
                    bouton(
                        "Ranger les livres cochés",
                        lambda: m.ranger([i for i, c in coches if c.isChecked()]),
                        True,
                    )
                )
            else:
                L.addWidget(rien)
        elif cle == "babelio":
            for i in m.trier(e["babelio"]):
                self.carte(
                    i,
                    self.resume(i),
                    bouton("Ouvrir Babelio", lambda i=i: self.ouvrir(i)),
                    bouton(
                        "C'est reporté",
                        lambda i=i: m.etiqueter([i], plus=["babelio"]),
                        True,
                    ),
                )
            if not e["babelio"]:
                L.addWidget(rien)
        elif cle == "supprimer":
            if not e["connectee"]:
                L.addWidget(QLabel("Il faut la liseuse pour cette étape."))
            for i in m.trier(e["supprimer"]):
                L.addWidget(QLabel("• " + m.titre(i)))
            if e["supprimer"]:
                L.addWidget(
                    bouton(
                        f"Supprimer ces {len(e['supprimer'])} livres de la liseuse…",
                        lambda: self.supprimer(e["supprimer"]),
                        True,
                    )
                )
            elif e["connectee"]:
                L.addWidget(rien)
        elif cle == "recharger":
            for i in sorted(e["sur"], key=m.titre):
                L.addWidget(QLabel("• " + m.titre(i)))
            L.addWidget(
                bouton("Ouvrir « Mes recommandations »", self.recommandations, True)
            )
        elif cle == "suivi":
            for t, ids in alertes(e):
                L.addWidget(QLabel(f"<b>{t}</b>"))
                for i in ids:
                    w = (
                        [
                            bouton(
                                "Retirer onkindle",
                                lambda i=i: m.etiqueter([i], moins=["onkindle"]),
                            )
                        ]
                        if ids is e["fantomes"]
                        else []
                    )
                    self.carte(i, "", *w)
            if not e["connectee"]:
                L.addWidget(QLabel("Il faut la liseuse pour cette étape."))
            elif not alertes(e):
                L.addWidget(rien)
        L.addStretch(1)


def alertes(e):
    r = []
    if e["sans_md5"]:
        r.append(
            (
                "Progression pas encore suivie : ouvre le livre, puis reconnecte la liseuse",
                e["sans_md5"],
            )
        )
    if e["fantomes"]:
        r.append(("Marqués « onkindle » mais absents de la liseuse", e["fantomes"]))
    return r


def nombre(e, cle):
    if cle == "suivi":
        return len(e["sans_md5"]) + len(e["fantomes"])
    return len(e[cle])


def pastille(e, cle):
    if cle == "connecter":
        return "✓" if e["connectee"] else "○"
    if cle == "recharger":
        return "→"
    if cle in ("supprimer", "suivi") and not e["connectee"]:
        return "○"
    return str(nombre(e, cle)) if nombre(e, cle) else "✓"


# --- B : tableau ---------------------------------------------------------
class Tableau(QDialog, Commun):
    COLS = ("Livre", "Lu", "Note", "Début", "Fin", "Rangé", "Babelio", "Liseuse")

    def __init__(self, gui, m):
        QDialog.__init__(self, gui)
        self.gui, self.m = gui, m
        self.setWindowTitle("Ménage de la liseuse (PROTOTYPE B)")
        self.resize(1180, 600)
        v = QVBoxLayout(self)
        self.haut = QLabel()
        v.addWidget(self.haut)
        t = self.t = QTableWidget(0, len(self.COLS))
        t.setHorizontalHeaderLabels(self.COLS)
        t.verticalHeader().hide()
        t.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        t.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for k, l in enumerate((110, 110, 125, 125, 100, 190, 130), 1):
            t.setColumnWidth(k, l)
        v.addWidget(t, 1)
        self.bas = QLabel()
        self.bas.setWordWrap(True)
        v.addWidget(self.bas)
        h = QHBoxLayout()
        v.addLayout(h)
        self.b_ranger = bouton("", lambda: m.ranger(self.prets()), True)
        self.b_suppr = bouton("", lambda: self.supprimer(self.e["supprimer"]), True)
        h.addWidget(self.b_ranger)
        h.addWidget(self.b_suppr)
        h.addWidget(bouton("Mes recommandations", self.recommandations))
        h.addStretch(1)
        h.addWidget(bouton("Fermer", self.close))
        self.rafraichir()

    def prets(self):
        return [i for i in self.e["ranger"] if i not in self.e["verifier"]]

    def rafraichir(self):
        e, m, t = self.m.etat(), self.m, self.t
        self.e = e
        self.haut.setText(
            f"✓ Liseuse connectée, {len(e['sur'])} livres."
            if e["connectee"]
            else "○ Liseuse non connectée : connecte-la d'abord de préférence, sinon la prochaine connexion peut écraser tes corrections."
        )
        lignes = m.trier(e["seance"]) + m.trier(e["en_cours"])
        t.setRowCount(0)
        t.setRowCount(len(lignes))
        for r, i in enumerate(lignes):

            def texte(c, s, alerte=False):
                it = QTableWidgetItem(s)
                if alerte:
                    it.setForeground(Qt.GlobalColor.red)
                t.setItem(r, c, it)

            pb = e["verifier"].get(i, [])
            texte(
                0,
                ("⚠ " if pb else "")
                + m.titre(i)
                + (f"  ({', '.join(pb)})" if pb else ""),
                bool(pb),
            )
            if i in e["en_cours"]:
                t.setCellWidget(r, 1, bouton("J'ai fini", lambda i=i: self.fini(i)))
                texte(2, f"{100 * (m.val('#ko_progfloat', i) or 0):.0f} % lu")
                texte(7, "présent" if i in e["sur"] else "")
                continue
            texte(1, "✓")
            t.setCellWidget(r, 2, choix_note(m, i))
            t.setCellWidget(r, 3, choix_date(m, i, DEBUT))
            t.setCellWidget(r, 4, choix_date(m, i, FIN))
            if i in e["ranger"]:
                t.setCellWidget(r, 5, bouton("Ranger", lambda i=i: m.ranger([i])))
            else:
                texte(5, "✓")
            if "babelio" in m.tags(i):
                texte(6, "✓")
            else:
                w = QWidget()
                h = QHBoxLayout(w)
                h.setContentsMargins(0, 0, 0, 0)
                h.addWidget(bouton("Ouvrir", lambda i=i: self.ouvrir(i)))
                h.addWidget(
                    bouton("Reporté", lambda i=i: m.etiqueter([i], plus=["babelio"]))
                )
                t.setCellWidget(r, 6, w)
            if i in e["sur"]:
                t.setCellWidget(
                    r, 7, bouton("Supprimer…", lambda i=i: self.supprimer([i]))
                )
            else:
                texte(7, "✓ absent" if e["connectee"] else "○ inconnu")
        self.b_ranger.setText(f"Ranger les {len(self.prets())} complets")
        self.b_ranger.setEnabled(bool(self.prets()))
        self.b_suppr.setText(f"Supprimer les {len(e['supprimer'])} lus de la liseuse…")
        self.b_suppr.setEnabled(bool(e["supprimer"]))
        self.bas.setText(
            "<br>".join(
                f"⚠ {x} : {', '.join(m.titre(i) for i in ids)}" for x, ids in alertes(e)
            )
        )


# --- C : bandeau sur la vraie liste --------------------------------------
class Bandeau(QFrame, Commun):
    COLONNES = ["title", "authors", "rating", "#read", DEBUT, FIN, "tags"]

    def __init__(self, gui, m):
        QFrame.__init__(self, gui)
        self.gui, self.m, self.cle = gui, m, "connecter"
        self.setFrameShape(QFrame.Shape.StyledPanel)
        v = QVBoxLayout(self)
        v.setContentsMargins(8, 4, 8, 4)
        h = QHBoxLayout()
        v.addLayout(h)
        self.b = {}
        for cle, _ in ETAPES:
            t = self.b[cle] = QToolButton()
            t.setCheckable(True)
            t.clicked.connect(lambda _=False, c=cle: self.aller(c))
            h.addWidget(t)
        h.addStretch(1)
        h.addWidget(bouton("Quitter le ménage", self.close))
        self.bas = QHBoxLayout()
        v.addLayout(self.bas)
        vue = gui.library_view
        self.avant = (
            vue.get_state(),
            gui.search.current_text,
            dict(gui.current_db.data.marked_ids),
        )
        etat = vue.get_state()
        cols = [c for c in self.COLONNES if c in vue.column_map]
        reste = [c for c in vue.column_map if c not in cols]
        etat["hidden_columns"] = [c for c in reste if c != "ondevice"]
        etat["column_positions"] = {
            c: k
            for k, c in enumerate(
                ["ondevice"] + cols + [c for c in reste if c != "ondevice"]
            )
        }
        etat["column_sizes"].update(
            {
                "title": 330,
                "authors": 190,
                "rating": 90,
                "#read": 60,
                DEBUT: 120,
                FIN: 120,
                "tags": 330,
            }
        )
        vue.allow_save_state = False
        vue.apply_state(etat, save_state=False)
        lay = gui.centralwidget.layout()
        lay.insertWidget(lay.indexOf(gui.layout_container), self)
        vue.selectionModel().currentRowChanged.connect(self.ligne_changee)
        self.aller("verifier" if m.connectee() else "connecter")

    texte_babelio = None

    def ligne_changee(self, *a):
        i = self.choisi() if self.isVisible() and self.cle == "babelio" else None
        if i is not None and self.texte_babelio:
            self.texte_babelio.setText(f"<b>{self.m.titre(i)}</b> : {self.resume(i)}")

    def ids(self):
        e = self.e
        return {
            "connecter": e["seance"] | e["en_cours"],
            "verifier": set(e["verifier"]) | e["en_cours"],
            "ranger": e["ranger"],
            "babelio": e["babelio"],
            "supprimer": e["supprimer"],
            "recharger": e["sur"],
            "suivi": e["sans_md5"] | e["fantomes"],
        }[self.cle]

    def aller(self, cle):
        self.cle = cle
        self.rafraichir()

    def choisi(self):
        i = self.gui.library_view.current_id
        return i if i in self.ids() else None

    def rafraichir(self):
        e = self.e = self.m.etat()
        m = self.m
        for cle, nom in ETAPES:
            self.b[cle].setText(f"{nom}  {pastille(e, cle)}")
            self.b[cle].setChecked(cle == self.cle)
        garde = self.gui.library_view.current_id
        self.gui.current_db.set_marked_ids(self.ids())
        self.gui.search.set_search_string("marked:true")
        if garde in self.ids():
            self.gui.library_view.select_rows([garde])
        elif self.ids():
            self.gui.library_view.set_current_row(0)
        self.texte_babelio = None
        vider(self.bas)
        t = QLabel(AIDE[self.cle])
        t.setWordWrap(True)
        self.bas.addWidget(t, 1)

        def sur_choisi(f):
            i = self.choisi()
            if i is not None:
                f(i)

        A = self.bas.addWidget
        if self.cle == "connecter" and e["connectee"]:
            t.setText(
                f"✓ Liseuse connectée, {len(e['sur'])} livres. Ci-dessous, les livres de cette séance."
            )
        elif self.cle == "verifier":
            t.setText(
                "Corrige dans la liste. "
                + " · ".join(
                    f"{m.titre(i)} : {', '.join(p)}" for i, p in e["verifier"].items()
                )
            )
            A(bouton("J'ai fini le livre sélectionné", lambda: sur_choisi(self.fini)))
        elif self.cle == "ranger":
            p = [i for i in e["ranger"] if i not in e["verifier"]]
            A(bouton(f"Ranger les {len(p)} complets", lambda: m.ranger(p), True))
        elif self.cle == "babelio":
            i = self.choisi()
            if i is not None:
                t.setText(f"<b>{m.titre(i)}</b> : {self.resume(i)}")
            self.texte_babelio = t
            A(bouton("Ouvrir Babelio", lambda: sur_choisi(self.ouvrir)))
            A(
                bouton(
                    "C'est reporté",
                    lambda: sur_choisi(lambda i: m.etiqueter([i], plus=["babelio"])),
                    True,
                )
            )
        elif self.cle == "supprimer":
            b = bouton(
                "Supprimer de la liseuse…", lambda: self.supprimer(e["supprimer"]), True
            )
            b.setEnabled(bool(e["supprimer"]))
            A(b)
        elif self.cle == "recharger":
            A(bouton("Ouvrir « Mes recommandations »", self.vers_recommandations, True))
        elif self.cle == "suivi":
            t.setText(
                " · ".join(
                    f"{x} : {', '.join(m.titre(i) for i in ids)}"
                    for x, ids in alertes(e)
                )
                or "Tout est en ordre."
            )
            if e["fantomes"]:
                A(
                    bouton(
                        "Retirer onkindle des absents",
                        lambda: m.etiqueter(e["fantomes"], moins=["onkindle"]),
                    )
                )

    def vers_recommandations(self):
        self.close()
        self.recommandations()

    def closeEvent(self, ev):
        etat, recherche, marques = self.avant
        self.gui.library_view.selectionModel().currentRowChanged.disconnect(
            self.ligne_changee
        )
        vue = self.gui.library_view
        self.gui.current_db.set_marked_ids(marques)
        self.gui.search.set_search_string(recherche)
        vue.apply_state(etat, save_state=False)
        vue.allow_save_state = True
        self.gui.centralwidget.layout().removeWidget(self)
        QFrame.closeEvent(self, ev)


class Menage(InterfaceAction):
    name = "lmelp MENAGE PROTOTYPE"
    action_spec = (
        "Ménage de la liseuse",
        None,
        "Traiter les lectures terminées",
        "Ctrl+Shift+K",
    )
    action_add_menu = True
    popup_type = QToolButton.ToolButtonPopupMode.MenuButtonPopup
    action_type = "current"

    def genesis(self):
        r = self.load_resources(["lmelp.png", "babelio.json"])
        image = QPixmap()
        image.loadFromData(r["lmelp.png"])
        self.qaction.setIcon(QIcon(image))
        self.qaction.triggered.connect(self.ouvrir)
        self.babelio = r.get("babelio.json") or b"{}"
        self.vue = self.m = None
        self.menu = QMenu(self.gui)
        self.qaction.setMenu(self.menu)
        self.menu.aboutToShow.connect(self.remplir_menu)

    def initialization_complete(self):
        if self.copie():
            self.m = Moteur(self.gui, self.Dispatcher, self.babelio)
            self.m.abonnes.append(self.rafraichir)
            self.m.brancher()
            QTimer.singleShot(1000, self.m.regle_100)

    def copie(self):
        return os.path.exists(
            os.path.join(self.gui.current_db.library_path, "PROTOTYPE")
        )

    def remplir_menu(self):
        m = self.menu
        m.clear()
        for cle, nom in VARIANTES.items():
            a = m.addAction("PROTOTYPE " + nom)
            a.setCheckable(True)
            a.setChecked(prefs["variante"] == cle)
            a.triggered.connect(lambda _=False, c=cle: self.changer(c))
        if self.m:
            m.addSeparator()
            oui = self.m.connectee()
            m.addAction(
                "PROTOTYPE "
                + ("débrancher" if oui else "connecter")
                + " la fausse liseuse",
                lambda: self.m.fausse_liseuse(not oui),
            )

    def changer(self, cle):
        prefs["variante"] = cle
        self.ouvrir()

    def ouvrir(self):
        if not self.m:
            return error_dialog(
                self.gui,
                "PROTOTYPE",
                "Cette bibliothèque n'est pas la copie créée par lancer.sh.",
                show=True,
            )
        if self.vue and self.vue.isVisible():
            self.vue.close()
        self.m.regle_100()
        self.vue = {"A": Assistant, "B": Tableau, "C": Bandeau}[prefs["variante"]](
            self.gui, self.m
        )
        self.vue.show()

    def rafraichir(self):
        # Pas pendant une saisie : le champ serait détruit sous les doigts
        if (
            self.vue
            and self.vue.isVisible()
            and not isinstance(QApplication.activePopupWidget(), QWidget)
        ):
            self.vue.rafraichir()

    def shutting_down(self):
        if self.vue and self.vue.isVisible():
            self.vue.close()
