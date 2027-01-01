# ruff: noqa
# PROTOTYPE jetable (ticket #552) : la fenêtre « Mes lectures » et le bouton « lmelp », sur la copie
# créée par lancer.sh. La liseuse est un dossier ; la vraie Kindle est refusée.
import os
from datetime import datetime

from calibre.gui2 import error_dialog, open_url, question_dialog
from calibre.gui2.actions import InterfaceAction
from calibre.utils.date import local_tz
from calibre_plugins.lmelp_menage.moteur import DEBUT, FIN, Moteur, absent
from qt.core import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QDate,
    QDateEdit,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QIcon,
    QLabel,
    QMenu,
    QPixmap,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTimer,
    QToolButton,
    QUrl,
    QVBoxLayout,
    QWidget,
)


def bouton(texte, f, principal=False):
    b = QPushButton(texte)
    b.setAutoDefault(False)
    if principal:
        b.setStyleSheet("font-weight:bold")
    b.clicked.connect(lambda _=False: f())
    return b


def choix_note(m, i):
    # Notes entières seulement ; une demi-étoile déjà présente reste affichée telle quelle
    c = QComboBox()
    c.addItem("—", 0)
    actuelle = m.val("rating", i) or 0
    for n in range(1, 11):
        if n % 2 == 0 or n == actuelle:
            c.addItem("★" * (n // 2) + ("½" if n % 2 else ""), n)
    c.setCurrentIndex(c.findData(actuelle))
    c.activated.connect(lambda k: m.ecrire("rating", {i: c.itemData(k) or None}))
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
        self.close()  # une seule fonction à la fois
        if not a.active:
            a.entrer()

    def ouvrir(self, i):
        open_url(QUrl(self.m.fiche(i)["url"] or "https://www.babelio.com/"))

    def resume(self, i):
        f = self.m.fiche(i)
        return f"Note {f['note']} · lu du {f['debut']} au {f['fin']}"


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


# --- B : tableau ---------------------------------------------------------
def pluriel(n, un, plusieurs):
    return f"{n} {un if n == 1 else plusieurs}"


def avec_aide(w, aide):
    w.setToolTip(aide)
    return w


def table(cols, largeurs):
    t = QTableWidget(0, len(cols))
    for k, (nom, aide) in enumerate(cols):
        t.setHorizontalHeaderItem(k, avec_aide(QTableWidgetItem(nom), aide))
    t.verticalHeader().hide()
    t.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
    t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    t.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
    for k, l in enumerate(largeurs, 1):
        t.setColumnWidth(k, l)
    return t


class Tableau(QDialog, Commun):
    FINIS = (
        ("Livre", ""),
        ("Reste à faire", "Les étapes restantes ; la prochaine est en gras"),
        ("Note", "Écrite aussitôt dans Calibre"),
        ("Début", "Écrite aussitôt dans Calibre"),
        ("Fin", "Écrite aussitôt dans Calibre"),
        ("Tags", "onkindle devient lu"),
        ("Babelio", "Le tag babelio, une fois ta lecture saisie sur le site"),
        ("Liseuse", "Le fichier sur la liseuse ; le livre reste dans Calibre"),
    )
    EN_COURS = (
        ("Livre", ""),
        ("Progression", "D'après KOReader, à la dernière synchro"),
        ("Début", ""),
        ("Liseuse", ""),
        ("Livre fini ?", "Pour un livre fini sans que la liseuse le sache"),
    )

    def __init__(self, gui, m):
        QDialog.__init__(self, gui)
        self.gui, self.m = gui, m
        self.setWindowTitle("lmelp - Mes lectures")
        self.resize(min(1400, gui.screen().availableGeometry().width() - 40), 660)
        v = QVBoxLayout(self)
        self.haut = QLabel()
        v.addWidget(self.haut)
        self.titre_finis = QLabel()
        v.addWidget(self.titre_finis)
        self.t = table(self.FINIS, (290, 90, 110, 110, 120, 205, 100))
        v.addWidget(self.t, 1)
        self.titre_en_cours = QLabel()
        v.addWidget(self.titre_en_cours)
        self.t2 = table(self.EN_COURS, (110, 110, 120, 160))
        v.addWidget(self.t2)
        self.suivi = QLabel()
        self.suivi.setWordWrap(True)
        v.addWidget(self.suivi)
        v.addStretch(0)
        h = QHBoxLayout()
        v.addLayout(h)
        self.b_ranger = avec_aide(
            bouton("", lambda: m.ranger(self.prets()), True),
            "Les livres dont la note et les dates sont en ordre : pose lu, retire "
            "onkindle, arrête le suivi KOReader (MD5 vidé)",
        )
        self.b_suppr = bouton("", lambda: self.supprimer(self.e["supprimer"]), True)
        self.b_fantomes = avec_aide(
            bouton("", lambda: m.etiqueter(self.e["fantomes"], moins=["onkindle"])),
            "Livres non lus marqués onkindle, mais absents de la liseuse",
        )
        h.addWidget(self.b_ranger)
        h.addWidget(self.b_suppr)
        h.addWidget(self.b_fantomes)
        h.addStretch(1)
        h.addWidget(bouton("Mes recommandations", self.recommandations))
        h.addWidget(bouton("Fermer", self.close))
        self.rafraichir()

    def prets(self):
        return [i for i in self.e["ranger"] if i not in self.e["verifier"]]

    def reste(self, i):
        e = self.e
        r = [
            f"<span style='color:#e05050'>{p}</span>" for p in e["verifier"].get(i, [])
        ]
        r += [
            nom
            for cle, nom in (
                ("ranger", "tags"),
                ("sans_babelio", "Babelio"),
                ("supprimer", "liseuse"),
            )
            if i in e[cle]
        ]
        if r:
            r[0] = f"<b>{r[0]}</b>"
        return ", ".join(r)

    def bilan(self):
        e = self.e
        r = [
            texte
            for n, texte in (
                (
                    len(e["verifier"]),
                    pluriel(
                        len(e["verifier"]), "livre à corriger", "livres à corriger"
                    ),
                ),
                (len(e["ranger"]), f"{len(e['ranger'])} à passer en « lu »"),
                (
                    len(e["sans_babelio"]),
                    f"{len(e['sans_babelio'])} à reporter dans Babelio",
                ),
                (
                    len(e["supprimer"]),
                    f"{len(e['supprimer'])} à supprimer de la liseuse",
                ),
            )
            if n
        ]
        return "Reste : " + " · ".join(r) if r else "✓ Tout est fait."

    def bouton_tags(self, i):
        m = self.m
        kindle, lu = "onkindle" in m.tags(i), "lu" in m.tags(i)
        texte = (
            "retirer onkindle"
            if kindle and lu
            else "onkindle → lu"
            if kindle
            else "arrêter le suivi"
            if lu
            else "poser lu"
        )
        gestes = ([] if lu else ["pose le tag lu"]) + (
            ["retire le tag onkindle"] if kindle else []
        )
        if m.val("#ko_md5", i):
            gestes.append("arrête le suivi KOReader (MD5 vidé)")
        return avec_aide(bouton(texte, lambda: m.ranger([i])), " · ".join(gestes))

    def rafraichir(self):
        e, m, t = self.m.etat(), self.m, self.t
        self.e = e
        e["sans_babelio"] = {i for i in e["seance"] if "babelio" not in m.tags(i)}
        self.haut.setText(
            f"<big><b>{self.bilan()}</b></big><br>"
            + (
                f"✓ Liseuse connectée, {len(e['sur'])} livres."
                if e["connectee"]
                else "○ Liseuse non connectée : connecte-la d'abord de préférence, sinon la prochaine connexion peut écraser tes corrections."
            )
        )
        gris = self.palette().placeholderText()

        def texte(t, r, c, s, fait=False):
            it = QTableWidgetItem(s)
            it.setToolTip(s)
            if fait:
                it.setForeground(gris)
            t.setItem(r, c, it)

        lus, en_cours = m.trier(e["seance"]), m.trier(e["en_cours"])
        self.titre_finis.setText(f"<b>Terminées ({len(lus)})</b>")
        self.titre_en_cours.setText(f"<b>En cours ({len(en_cours)})</b>")
        for w, n in (
            (self.titre_finis, lus),
            (self.t, lus),
            (self.titre_en_cours, en_cours),
            (self.t2, en_cours),
        ):
            w.setVisible(bool(n))

        t = self.t
        position = t.verticalScrollBar().value()
        t.setRowCount(0)
        t.setRowCount(len(lus))
        for r, i in enumerate(lus):
            texte(t, r, 0, m.titre(i))
            q = QLabel(self.reste(i))
            q.setContentsMargins(4, 0, 4, 0)
            q.setToolTip(q.text())
            t.setCellWidget(r, 1, q)
            t.setCellWidget(r, 2, choix_note(m, i))
            t.setCellWidget(r, 3, choix_date(m, i, DEBUT))
            t.setCellWidget(r, 4, choix_date(m, i, FIN))
            if i in e["ranger"]:
                t.setCellWidget(r, 5, self.bouton_tags(i))
            else:
                texte(t, r, 5, "✓ lu", True)
            if i not in e["sans_babelio"]:
                texte(t, r, 6, "✓ taggé", True)
            else:
                w = QWidget()
                h = QHBoxLayout(w)
                h.setContentsMargins(0, 0, 0, 0)
                h.addWidget(
                    avec_aide(
                        bouton("Voir la page", lambda i=i: self.ouvrir(i)),
                        "Ouvre Babelio dans le navigateur ; à toi de saisir la lecture",
                    )
                )
                h.addWidget(
                    avec_aide(
                        bouton(
                            "Poser le tag",
                            lambda i=i: m.etiqueter([i], plus=["babelio"]),
                        ),
                        "Pose le tag babelio dans Calibre ; rien n'est envoyé au site",
                    )
                )
                t.setCellWidget(r, 6, w)
            if i in e["sur"]:
                t.setCellWidget(
                    r, 7, bouton("Supprimer…", lambda i=i: self.supprimer([i]))
                )
            else:
                texte(
                    t, r, 7, "✓ supprimé" if e["connectee"] else "non connectée", True
                )
        t.verticalScrollBar().setValue(position)

        t = self.t2
        t.setRowCount(0)
        t.setRowCount(len(en_cours))
        for r, i in enumerate(en_cours):
            texte(t, r, 0, m.titre(i))
            texte(t, r, 1, f"{100 * (m.val('#ko_progfloat', i) or 0):.0f} %")
            texte(t, r, 2, m.fiche(i)["debut"])
            texte(
                t,
                r,
                3,
                "présent"
                if i in e["sur"]
                else "absent"
                if e["connectee"]
                else "non connectée",
            )
            t.setCellWidget(r, 4, bouton("Marquer comme lu", lambda i=i: self.fini(i)))
        # Juste la hauteur de ses lignes : la place va aux lectures terminées
        t.setFixedHeight(
            t.horizontalHeader().sizeHint().height()
            + sum(t.rowHeight(r) for r in range(min(len(en_cours), 5)))
            + 4
        )
        n = len(self.prets())
        self.b_ranger.setText(f"Passer {pluriel(n, 'livre', 'livres')} en « lu »")
        self.b_ranger.setVisible(bool(n))
        n = len(e["supprimer"])
        self.b_suppr.setText(
            f"Supprimer {pluriel(n, 'livre lu', 'livres lus')} de la liseuse…"
        )
        self.b_suppr.setVisible(bool(n))
        n = len(e["fantomes"])
        self.b_fantomes.setText(f"Retirer onkindle de {pluriel(n, 'livre', 'livres')}")
        self.b_fantomes.setVisible(bool(n))
        self.suivi.setText(
            "<br>".join(
                f"⚠ {x} : {', '.join(m.titre(i) for i in ids)}" for x, ids in alertes(e)
            )
        )


class Menage(InterfaceAction):
    name = "lmelp MENAGE PROTOTYPE"
    action_spec = (
        "lmelp",
        None,
        "Mes recommandations, mes lectures",
        None,
    )
    action_add_menu = True
    popup_type = QToolButton.ToolButtonPopupMode.InstantPopup
    action_type = "current"

    def genesis(self):
        r = self.load_resources(["lmelp.png", "babelio.json"])
        image = QPixmap()
        image.loadFromData(r["lmelp.png"])
        self.qaction.setIcon(QIcon(image))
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
        m.addAction("Mes recommandations", self.recommandations)
        m.addAction("Mes lectures", self.ouvrir)
        if self.m:
            m.addSeparator()
            oui = self.m.connectee()
            m.addAction(
                "PROTOTYPE "
                + ("débrancher" if oui else "connecter")
                + " la fausse liseuse",
                lambda: self.m.fausse_liseuse(not oui),
            )

    def recommandations(self):
        if self.vue and self.vue.isVisible():
            self.vue.close()
        a = self.gui.iactions.get("lmelp PROTOTYPE")
        if a and not a.active:
            a.entrer()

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
        a = self.gui.iactions.get("lmelp PROTOTYPE")
        if a and a.active:
            a.sortir()
        self.m.regle_100()
        self.vue = Tableau(self.gui, self.m)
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
