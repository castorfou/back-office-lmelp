# ruff: noqa
# PROTOTYPE : exécuté par lancer.sh dans le Python de Calibre, sur la copie seulement.
# Fabrique une séance de ménage à partir des dernières lectures réelles, et la fausse
# liseuse (un dossier). Relancer lancer.sh remet tout au départ.
import os
import shutil
import sys
from datetime import timedelta

from calibre.ebooks.metadata.meta import set_metadata
from calibre.gui2 import dynamic, gprefs
from calibre.library import db as ouvrir
from calibre.utils.config import JSONConfig, prefs


lib = sys.argv[1]
# Pas d'assert : le Python de Calibre les ignore
if not os.path.exists(os.path.join(lib, "PROTOTYPE")):
    raise SystemExit("pas la copie : arrêt")
prefs["library_path"] = lib
dynamic.set("welcome_wizard_was_run", True)
for barre in ("action-layout-toolbar", "action-layout-toolbar-device"):
    # Un seul bouton « lmelp » : celui des recommandations passe dans son menu
    gprefs[barre] = ["lmelp MENAGE PROTOTYPE"] + [
        a
        for a in gprefs[barre]
        if a not in ("lmelp MENAGE PROTOTYPE", "lmelp PROTOTYPE")
    ]
# La fausse liseuse n'a pas de données KOReader : pas de synchro automatique ici
ko = JSONConfig(os.path.join("plugins", "KOReader Sync.json"))
if ko:
    ko["checkbox_enable_automatic_sync"] = False
    ko["checkbox_enable_scheduled_progressync"] = False

base = ouvrir(lib)
db = base.new_api
V = JSONConfig("plugins/lmelp_menage_scenario")
if "depart" in V:  # remettre les livres touchés la fois précédente
    for champ, valeurs in V["depart"].items():
        db.set_field(champ, {int(i): v for i, v in valeurs.items()})

virtuelle = db.pref("virtual_libraries", {}).get("guillaume", "")
mien = db.search(virtuelle) if virtuelle else set(db.all_book_ids())
epub = {i for i in mien if "EPUB" in (db.formats(i) or ())}
finis = [
    i
    for i in sorted(
        (
            i
            for i in epub
            if db.field_for("#ko_finish", i) and "lu" in db.field_for("tags", i)
        ),
        key=lambda i: db.field_for("#ko_finish", i),
        reverse=True,
    )
    if (db.field_for("#ko_progfloat", i) or 0) >= 1
][:7]
if len(finis) < 7:
    raise SystemExit("pas assez de lectures pour le scénario")
en_cours = sorted(
    i for i in db.search("#ko_status:=reading") & epub if not db.field_for("#read", i)
)[:2]
neufs = sorted(db.search('tags:"=onkindle" and #ko_md5:false') & epub - set(en_cours))[
    :2
]
touches = finis + en_cours + neufs
CHAMPS = (
    "tags",
    "rating",
    "#read",
    "#ko_status",
    "#ko_progfloat",
    "#ko_md5",
    "#ko_start",
    "#ko_finish",
)
# Le tableau peut aussi retirer onkindle à d'autres livres que ceux du scénario
memoire = set(touches) | set(db.search('tags:"=onkindle"'))
V["depart"] = {c: {str(i): db.field_for(c, i) for i in memoire} for c in CHAMPS}


def poser(champ, i, v):
    db.set_field(champ, {i: v})


normal, cent, sans_note, inverse, parti, lettres, reste = finis
for i in finis:
    tags = set(db.field_for("tags", i)) - {"babelio"}
    poser("tags", i, tuple(tags if i == reste else (tags - {"lu"}) | {"onkindle"}))
    if i != reste:
        poser("#ko_md5", i, "f" * 32)
    if not db.field_for("rating", i):
        poser("rating", i, 8)
for i, pct in ((cent, 1.0), (lettres, 0.31)):  # pas marqués « Terminé » dans KOReader
    poser("#read", i, False)
    poser("#ko_status", i, "reading")
    poser("#ko_progfloat", i, pct)
poser("rating", sans_note, None)
poser("#ko_finish", inverse, db.field_for("#ko_start", inverse) - timedelta(days=2))

liseuse = os.path.join(os.path.dirname(lib.rstrip("/")), "fausse-liseuse")
shutil.rmtree(liseuse, ignore_errors=True)
os.makedirs(liseuse)
for i in touches:
    if i in (parti, reste) or (neufs and i == neufs[-1]):
        continue  # supprimés sur la liseuse, ou marqués onkindle sans y être
    f = os.path.join(liseuse, f"{i}.epub")
    db.copy_format_to(i, "EPUB", f)
    with open(f, "r+b") as flux:
        set_metadata(flux, db.get_metadata(i), "epub")
for nom, i in (
    ("terminé", normal),
    ("à 100 %", cent),
    ("sans note", sans_note),
    ("fin avant début", inverse),
    ("supprimé sur la liseuse", parti),
    ("fini à 31 %", lettres),
    ("reste Babelio", reste),
):
    print(f"  {nom} : {db.field_for('title', i)}")
base.close()
