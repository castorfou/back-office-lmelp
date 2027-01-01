# Plugin Calibre

Le code du plugin est dans `tools/calibre-plugin/plugin/`. Ce dossier part dans le ZIP que
le backend assemble à chaque téléchargement ; le ZIP n'est ni commité ni publié ailleurs.

## Deux couches

| Dossier | Contenu | Imports permis |
|---|---|---|
| `regles/` | Les décisions : valider, choisir, trier | Bibliothèque standard et `regles` |
| `adaptateur/` | Lire Calibre, afficher, appliquer | Calibre et Qt |

Une règle se teste avec pytest, sans Calibre. `tests/test_plugin_calibre_organisation.py`
vérifie les imports de `regles/`.

Un garde-fou lève une **exception**, jamais `assert` : Python supprime les `assert` quand
il tourne en mode optimisé. Le même test les refuse dans tout le plugin.

`__init__.py` déclare le nom, la version et la version minimale de Calibre. Il ne doit pas
importer Qt : Calibre le charge aussi sans interface. `actual_plugin` désigne la classe du
bouton, chargée avec l'interface.

## Le ZIP et l'adresse de lmelp

`plugin_calibre_service.construire_zip(adresse)` prend les `.py`, `.txt` et `.png` du
dossier et ajoute `lmelp.json`, qui contient l'adresse de lmelp. Un fichier d'un autre type
demande d'ajouter son extension à `EXTENSIONS`.

Le frontend transmet `window.location.origin` : derrière son nginx, le backend ne connaît
pas l'adresse vue par l'utilisateur.

Au démarrage, le plugin copie cette adresse dans ses réglages (`plugins/lmelp.json` du
dossier de configuration de Calibre) **seulement s'ils sont vides**. Une mise à jour garde
donc l'adresse choisie.

La validation de l'adresse existe dans `plugin_calibre_service.py` et dans
`regles/adresse.py`, qui ne peuvent pas partager de code. Les deux passent les cas de
`tests/fixtures/adresses_lmelp.py` : modifier l'une demande de modifier l'autre.

Dans l'image Docker, le `Dockerfile` du backend copie le dossier dans
`/app/tools/calibre-plugin/plugin/`, au même endroit relatif que dans le dépôt.

## Version

`version` dans `__init__.py` est la seule source : la page, le nom du ZIP et Calibre la
lisent là. Toute modification du dossier `plugin/` doit l'augmenter. En CI, le job
`version-plugin` refuse une PR qui l'oublie. Pour vérifier avant de pousser, après le commit :

```bash
python scripts/verifier_version_plugin.py origin/main
```

## Essayer dans Calibre

Les tests ne lancent pas Calibre : tout changement de `adaptateur/` s'essaie dans un vrai
Calibre. Pour ne pas toucher à sa propre configuration, en utiliser une à part :

```bash
export CALIBRE_CONFIG_DIRECTORY=/tmp/calibre-essai
calibre --with-library /tmp/calibre-essai-bibliotheque
```

- Installer par l'écran « Extensions ». Lui seul demande dans quelles barres d'outils mettre
  le bouton ; `calibre-customize -a` ne le fait pas.
- Redémarrer Calibre après chaque installation.
- `calibre-debug -g` affiche les erreurs du plugin dans le terminal.
