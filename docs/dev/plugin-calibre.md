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

## Les données reçues de lmelp

`adaptateur/donnees.py` appelle `GET /api/applis/plugin-calibre/livres`
([API](api.md#get-apiapplisplugin-calibrelivres)) au démarrage, sur « Actualiser » et quand
l'adresse change. Un seul appel à la fois.

- L'appel tourne dans un `ThreadedJob`, hors de l'interface ; le résultat revient par un
  `Dispatcher`. Ne jamais toucher à Qt ni aux réglages dans `telecharger()`.
- La tâche n'est pas arrêtable (`killable=False`) : Calibre ne prévient pas le plugin d'une
  tâche arrêtée à la main.
- Les réglages gardent la dernière réponse réussie dans
  `donnees = {"recus_le": secondes, "livres": [...]}`, écrite en une seule fois. Rien n'est
  écrit dans la base Calibre.
- `regles/donnees.py` refuse une réponse qui n'a pas la forme attendue, nomme la panne et
  compose la ligne du menu. Un champ inconnu est ignoré : lmelp peut en ajouter sans casser
  les plugins installés. Retirer un champ ou changer son type les casserait.

## La vue « Mes recommandations »

`regles/recommandations.py` choisit les livres et compose le texte du bandeau.
`adaptateur/recommandations.py` applique ce choix à la liste de Calibre et rend tout en sortant.

Le score passe par les marques de session de Calibre (`score|moyenne|nombre`), que deux colonnes
composites affichent. Rien n'est écrit dans les livres. La création des colonnes
(`adaptateur/colonnes.py`) est la seule écriture dans la bibliothèque.

Comportements de Calibre à connaître avant d'y toucher :

- **Colonnes enregistrées** : `allow_save_state` est à `False` pendant la vue, sinon Calibre garde
  les colonnes réduites. `apply_state()` le remet à `True` : le couper après l'appel.
- **Tri** : `apply_state()` ne rend que trois niveaux sans `max_sort_levels`.
- **Mode « surligner les résultats »** : une recherche n'y réduit pas la liste. Il est coupé
  pendant la vue.
- **Zone de recherche** : `set_search_string()` prend le focus et remplace le texte. Une fois dans la
  vue, utiliser `library_view.model().search()`.
- **Quitter à temps** : dans `shutting_down()` et `library_about_to_change()`, avant que Calibre
  n'enregistre ses colonnes ou n'ouvre l'autre bibliothèque.
- **Colonne nouvelle** : utilisable seulement après un redémarrage (regarder
  `library_view.column_map`), puis affichée d'office. Le plugin la masque une fois, grâce au
  réglage `colonnes_creees_dans`.

## Version

`version` dans `__init__.py` est la seule source : la page, le nom du ZIP et Calibre la
lisent là. Toute modification du dossier `plugin/` doit l'augmenter. En CI, le job
`version-plugin` refuse une PR qui l'oublie. Pour vérifier avant de pousser, après le commit :

```bash
python scripts/verifier_version_plugin.py origin/main
```

## Essai automatique dans un vrai Calibre

Le workflow `essai-calibre.yml` installe le ZIP de lmelp dans un vrai Calibre, sur un écran
virtuel et une bibliothèque de livres inventés. Il se lance sur les PR qui touchent
`tools/calibre-plugin/`, `plugin_calibre_service.py` ou le workflow. Il ne fait pas partie de
`quality-gate` : regarder son résultat avant de merger.

L'essai échoue si Calibre ne se ferme pas à temps, rend un code d'erreur, affiche une erreur
Python ou se ferme avant la fin du scénario. Chercher l'erreur Python est nécessaire : quand
un plugin plante, Calibre continue et rend le code 0. Une erreur en retrait est ignorée : c'est le
journal d'une tâche échouée, comme une panne de lmelp. Le message d'échec contient toute la
sortie de Calibre.

### Lancer l'essai à la main

Sur GitHub, pour n'importe quelle branche :

```bash
gh workflow run essai-calibre.yml --ref <branche>
```

Sur un ordinateur Linux avec Calibre 9 installé depuis le site officiel, `xvfb`, `xauth` et les
dépendances du projet :

```bash
CALIBRE_DEBUG=/opt/calibre/calibre-debug PYTHONPATH=src uv run pytest tools/calibre-plugin/essais
```

- Le devcontainer a une glibc trop ancienne (2.36) : Calibre 9.22 en demande une 2.38 ou plus.
- Fermer Calibre avant : il n'accepte qu'une fenêtre par utilisateur, et l'essai s'arrête avec
  « Un Calibre est déjà ouvert ». Pour la même raison, ne pas lancer deux essais à la fois.
- L'essai utilise ses propres réglages et sa propre bibliothèque, dans un dossier temporaire.

### Le faux lmelp

`essais/faux_lmelp.py` répond à la place de lmelp : aucun essai ne contacte un vrai site. La
fixture `lmelp` règle ses réponses avant `calibre.lancer(...)` :

```python
lmelp.codes = [200, None]  # répond au démarrage, puis plus rien
lmelp.attente = 10         # secondes avant chaque réponse
```

### Ajouter un cas

Un cas est fait de deux fichiers dans `tools/calibre-plugin/essais/` :

1. `scenarios/<nom>.py`, exécuté **dans Calibre** : il agit et note ce qu'il voit. Chaque
   `yield` rend la main à Calibre pendant ce nombre de secondes.

    ```python
    def essai(gui, observer):
        yield 1
        observer("livres", len(gui.current_db.new_api.all_book_ids()))
    ```

2. `test_<nom>.py`, exécuté par pytest : il vérifie ce qui a été noté.

    ```python
    def test_la_bibliotheque_est_ouverte(calibre) -> None:
        assert calibre.lancer("<nom>")["livres"] == len(LIVRES)
    ```

Ne pas écrire d'`assert` dans un scénario : le Python de Calibre les ignore. Une valeur notée
doit pouvoir s'écrire en JSON. Une fenêtre modale bloque le scénario : la fermer avec un
`QTimer` posé avant de l'ouvrir.

`pilote/outils.py` contient ce que les scénarios partagent. `photo(gui)` note la liste, les colonnes,
le tri, les marques, la recherche et la sélection : pour vérifier que Calibre est rendu comme avant,
comparer deux photos.

`calibre.lancer(...)` peut être appelé plusieurs fois dans un test : la bibliothèque et les réglages
restent, comme après un redémarrage. `avec_colonnes=False` part d'une bibliothèque sans les
colonnes de la vue.

Les livres factices et leurs scores sont dans `livres_inventes.py`. Le dépôt est public : n'y mettre
que des livres inventés.

### Changer de version de Calibre

Modifier `CALIBRE_VERSION` et `CALIBRE_SHA256` dans `essai-calibre.yml`. L'empreinte de
`calibre-<version>-x86_64.txz` est affichée sur la page de la release, dans
`kovidgoyal/calibre`.

## Essayer soi-même dans Calibre

L'essai automatique ne voit pas ce qui est laid ou peu clair : regarder aussi le résultat. Pour
ne pas toucher à sa propre configuration, en utiliser une à part :

```bash
export CALIBRE_CONFIG_DIRECTORY=/tmp/calibre-essai
calibre --with-library /tmp/calibre-essai-bibliotheque
```

- Installer par l'écran « Extensions ». Lui seul demande dans quelles barres d'outils mettre
  le bouton ; `calibre-customize -a` ne le fait pas.
- Redémarrer Calibre après chaque installation.
- `calibre-debug -g` affiche les erreurs du plugin dans le terminal.
