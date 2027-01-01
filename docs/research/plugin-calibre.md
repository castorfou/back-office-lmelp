# Recherche : ce que Calibre permet à un plugin

Ticket : castorfou/back-office-lmelp#545 (carte #544). Ce document rassemble des faits et
signale des pistes ; il ne tranche rien. Date de collecte : 2027-01-01.

**Versions lues** : Calibre **9.22.0** (publiée le 2027-01-01), branche principale au commit
[`5f88568`](https://github.com/kovidgoyal/calibre/commit/5f88568e76616b494e9b746fd55c109a92de9de4),
et KOReader au commit
[`f2b9777`](https://github.com/koreader/koreader/commit/f2b9777d223179e4c208c2c845d1c6bf3d11d4f3).
Le code a été lu, **rien n'a été exécuté**. La version installée chez l'utilisateur n'est pas
connue : une version plus ancienne peut différer.

Chaque affirmation porte son niveau de preuve :

- **[doc]** : manuel, ou docstring d'une API destinée aux plugins ;
- **[code]** : comportement lu dans le code, sans garantie de stabilité ;
- **[réel]** : à vérifier dans un vrai Calibre (liste en section 9).

## Réponses courtes

1. **Colonne de score** : oui, par une API prévue pour les plugins
   (`CreateNewCustomColumn`), qui ouvre une boîte de dialogue. **Un redémarrage est
   nécessaire, une seule fois.** Écrire dans la colonne **change `last_modified`** des livres
   dont la valeur change, et d'eux seuls.
2. **Une autre voie évite toute écriture** : marquer les livres avec leur score
   (`set_marked_ids({id: score})`) et l'afficher dans une colonne composite
   `program: is_marked()`. Les marques durent le temps d'une session. À essayer dans le
   prototype.
3. **Filtrer et trier** : oui, dans la vraie liste. `marked:true` se combine avec la
   bibliothèque virtuelle active, le tri se fait par nom de colonne, et la sélection et
   l'envoi travaillent sur les lignes affichées.
4. **Appel HTTP de 5 à 10 s** : oui, sans figer la fenêtre, avec un `ThreadedJob` dont le
   retour passe par un `Dispatcher` vers le thread de l'interface.
5. **Bouton et réglages** : `action_spec` déclare le bouton ; Calibre demande à la première
   installation dans quelles barres le mettre. `JSONConfig('plugins/…')` garde l'adresse.
6. **Démarrage, connexion, fin d'envoi** : méthode `initialization_complete` ; signaux
   `device_connection_changed` et `device_metadata_available` ; **aucun signal dédié à la fin
   d'un envoi**, mais `job_manager.job_done` permet de comparer l'état après chaque tâche.
7. **Tests, installation, mise à jour** : `calibre-debug` exécute des tests avec les modules
   de Calibre, `calibre-customize` installe. **Calibre n'annonce pas les mises à jour d'un
   plugin personnel** absent de son index public.

Deux pièges pour la suite :

- `ondevice` n'est fiable qu'après `device_metadata_available`. **Liseuse absente, tous les
  livres sont `ondevice:false`** : la recherche 0' liste alors tous les `onkindle`.
- Écrire `None` dans la colonne d'un livre qui n'a pas de score compte comme un changement et
  touche son `last_modified`.

## 1. Colonne personnalisée

### 1.1 Création

- `CreateNewCustomColumn(gui).create_column(lookup_name, column_heading, datatype,
  is_multiple, display=…)` est décrite comme une API. Elle **ouvre la boîte de dialogue** de
  création, préremplie, que l'utilisateur valide ; `freeze_lookup_name=True` empêche de changer
  le nom `#…`. **[doc]** [gui2/preferences/create_custom_column.py l. 1082-1194](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/preferences/create_custom_column.py#L1082-L1194)
- Le résultat est `COLUMN_ADDED`, `CANCELED`, `DUPLICATE_KEY`, `MUST_RESTART`, etc. **[doc]**
  [gui2/preferences/create_custom_column.py l. 1198-1209](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/preferences/create_custom_column.py#L1198-L1209)
- « You or the user must restart calibre for the column(s) to be actually added ». **[doc]**
  [gui2/preferences/create_custom_column.py l. 1184](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/preferences/create_custom_column.py#L1184). Après l'ajout, Calibre bloque aussi
  ses préférences jusqu'au redémarrage (`must_restart_before_config`). **[code]**
  [gui2/preferences/create_custom_column.py l. 1293-1304](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/preferences/create_custom_column.py#L1293-L1304), [gui2/actions/preferences.py l. 99-103](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/actions/preferences.py#L99-L103)
- Sans dialogue : `db.create_custom_column(label, name, datatype, is_multiple, display=…)`,
  avec le nom **sans** `#`. **[code]** [db/legacy.py l. 1186-1191](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/db/legacy.py#L1186-L1191), [db/backend.py l. 1708-1728](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/db/backend.py#L1708-L1728).
  Cette méthode crée les tables sans rendre le champ utilisable : les tests de Calibre
  ferment et rouvrent la base avant d'écrire dans la colonne. [db/tests/reading.py l. 222-227](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/db/tests/reading.py#L222-L227)
- `gui.quit(restart=True)` redémarre Calibre ; c'est ce que fait sa propre fenêtre de
  préférences. **[code]** [gui2/actions/preferences.py l. 107-108](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/actions/preferences.py#L107-L108)
- Piste sans redémarrage : `gui.library_moved(chemin_actuel)` recharge la base courante ;
  Calibre s'en sert après une vérification de la bibliothèque. Aucun document ne la
  recommande pour une nouvelle colonne. **[code]** [gui2/actions/choose_library.py l. 743](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/actions/choose_library.py#L743),
  [srv/library_broker.py l. 275-283](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/srv/library_broker.py#L275-L283) ; effet sur une colonne neuve : **[réel]**
- Une colonne neuve est visible : seules les colonnes de `hidden_columns` sont masquées.
  **[code]** [gui2/library/views.py l. 1121-1130](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/library/views.py#L1121-L1130)

Pour savoir si la colonne existe : `'#score' in db.field_metadata.custom_field_metadata()`,
la source qu'utilise `CreateNewCustomColumn`. [gui2/preferences/create_custom_column.py l. 1216-1217](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/preferences/create_custom_column.py#L1216-L1217)

### 1.2 Écriture et date de modification

`db.new_api.set_field('#score', {book_id: valeur})` est l'API documentée ; elle renvoie les
livres réellement touchés. **[doc]** [db/cache.py l. 2357-2368](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/db/cache.py#L2357-L2368),
[manuel, interface base de données](https://manual.calibre-ebook.com/db_api.html)

- Tout livre touché passe par `_mark_as_dirty`, qui met `last_modified` à l'heure courante.
  **[code]** [db/cache.py l. 2416-2422](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/db/cache.py#L2416-L2422), [db/cache.py l. 2320-2335](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/db/cache.py#L2320-L2335)
- Une valeur **identique** est ignorée, donc sans effet sur la date. **[code]**
  [db/write.py l. 265-282](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/db/write.py#L265-L282)
- **Piège** : un livre sans valeur n'est pas dans la table en mémoire ; l'écriture de `None`
  est comparée à une sentinelle, diffère, et compte comme un changement. Il faut ne vider que
  les livres qui ont une valeur. **[code]** [db/write.py l. 267-274](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/db/write.py#L267-L274)
- Chaque livre touché voit aussi son fichier OPF réécrit en arrière-plan. **[code]**
  [db/backup.py l. 29-34](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/db/backup.py#L29-L34), [db/backup.py l. 112-135](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/db/backup.py#L112-L135)
- Aucune option de `set_field` n'évite la mise à jour de `last_modified`. Passer par
  `field.writer` ou par SQL le permettrait, mais ce sont des internes.

Conséquences d'une écriture de score :

- **Liseuse** : le pilote wifi force la gestion des métadonnées « à la connexion » et renvoie
  celles des livres dont `last_modified` a changé. Un score modifié sur un livre déjà présent
  provoque donc un renvoi de ses métadonnées, pas du fichier. **[code]**
  [devices/smart_device_app/driver.py l. 1832-1833](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/devices/smart_device_app/driver.py#L1832-L1833),
  [devices/smart_device_app/driver.py l. 899-918](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/devices/smart_device_app/driver.py#L899-L918),
  [devices/smart_device_app/driver.py l. 1599-1614](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/devices/smart_device_app/driver.py#L1599-L1614)
- **Copie Drive et lmelp** : `metadata.db` change à chaque recalcul. lmelp lit aussi le
  `last_modified` le plus récent de la bibliothèque (`calibre_service.py`, requête
  `ORDER BY b.last_modified DESC LIMIT 1`) : un score écrit peut y prendre la place d'une vraie
  modification.

### 1.3 Variante : le score dans les marques

- `set_marked_ids` accepte un dictionnaire `{id: valeur}` ; la valeur devient le texte de la
  marque. **[doc]** [db/view.py l. 472-489](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/db/view.py#L472-L489)
- La fonction de modèle `is_marked()` renvoie ce texte, dans l'interface seulement. **[doc]**
  [utils/formatter_functions.py l. 2306-2323](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/utils/formatter_functions.py#L2306-L2323)
- Une colonne `composite` de modèle `program: is_marked()`, avec `composite_sort: 'number'`,
  afficherait et trierait ce score. **[code]** [db/fields.py l. 289-293](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/db/fields.py#L289-L293),
  [db/fields.py l. 315-324](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/db/fields.py#L315-L324). `set_marked_ids` vide les caches des livres concernés, dont celui
  des colonnes composites. **[code]** [db/view.py l. 490-501](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/db/view.py#L490-L501), [db/cache.py l. 420-435](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/db/cache.py#L420-L435)
- On peut trier sur les marques sans aucune colonne (`marked` est un champ triable), mais par
  ordre **alphabétique** : compléter le score par des zéros. **[code]** [db/view.py l. 318-334](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/db/view.py#L318-L334),
  [db/view.py l. 41-43](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/db/view.py#L41-L43), [library/field_metadata.py l. 621-622](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/library/field_metadata.py#L621-L622)

| | Colonne `int`/`float` | Marques + colonne composite |
|---|---|---|
| Redémarrage à l'installation | oui, une fois | oui, une fois (zéro sans colonne) |
| `last_modified`, OPF, renvoi à la liseuse | oui, si le score change | non |
| Durée | jusqu'au prochain calcul | session Calibre |
| Lisible par lmelp | oui | non |
| Marques de l'utilisateur | intactes si l'on filtre par `#score` | remplacées |

La seconde colonne du tableau est une déduction du code : l'affichage reste **[réel]**.
Avec des marques textuelles, Calibre dessine une icône par libellé distinct en tête de ligne.
**[code]** [gui2/library/models.py l. 1473-1475](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/library/models.py#L1473-L1475)

Pour garder la réponse de lmelp sans toucher aux livres, `db.new_api.set_pref(nom, valeur,
namespace=…)` écrit dans les préférences de la bibliothèque (donc dans `metadata.db`).
**[code]** [db/cache.py l. 1602-1608](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/db/cache.py#L1602-L1608)

## 2. Filtrer et trier la liste

### 2.1 Filtrer

- Exemple du manuel : `gui.current_db.set_marked_ids(ids)`, puis
  `gui.search.setEditText('marked:true')` et `gui.search.do_search()`. **[doc]**
  [manual/plugin_examples/interface_demo/main.py l. 77-88](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/manual/plugin_examples/interface_demo/main.py#L77-L88)
- L'action intégrée « Livres marqués » utilise `gui.search.set_search_string('marked:true')`,
  qui par défaut ne remplit pas l'historique des recherches. **[code]**
  [gui2/actions/mark_books.py l. 201-202](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/actions/mark_books.py#L201-L202), [gui2/search_box.py l. 386-410](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/search_box.py#L386-L410)
- `set_marked_ids` **remplace** toutes les marques, y compris celles de l'utilisateur ;
  `add_marked_ids` les complète. **[code]** [db/view.py l. 483-489](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/db/view.py#L483-L489), [db/view.py l. 509-510](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/db/view.py#L509-L510)
- Les marques sont un attribut en mémoire de la vue : perdues à la fermeture et au changement
  de bibliothèque. **[code]** [db/view.py l. 114-120](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/db/view.py#L114-L120). Le manuel parle de marquage temporaire.
  **[doc]** [manual/gui.rst l. 676-678](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/manual/gui.rst?plain=1#L676-L678)
- **Bibliothèque virtuelle** : toute recherche est combinée par `and` avec la bibliothèque
  virtuelle active. Un livre marqué hors de `guillaume` n'apparaît pas. **[code]**
  [db/view.py l. 370-396](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/db/view.py#L370-L396). Pour compter 20 livres affichés, il faut les choisir parmi ceux de
  cette bibliothèque.
- Changer de bibliothèque virtuelle (`gui.apply_virtual_library`) pour la vue n'apporte rien :
  cela remplacerait `guillaume`. [gui2/search_restriction_mixin.py l. 526-533](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/search_restriction_mixin.py#L526-L533)
- Avec une vraie colonne, la recherche `#score:true` filtre sans marques : `true` trouve les
  livres qui ont une valeur. **[code]** [db/search.py l. 370](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/db/search.py#L370)
- Si l'utilisateur a activé le mode « surligner », la recherche **ne filtre pas**, elle
  surligne. **[code]** [gui2/library/models.py l. 658-672](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/library/models.py#L658-L672)

### 2.2 Trier

- `gui.library_view.sort_by_named_field('#score', False)` trie en ordre décroissant et place
  l'indicateur sur l'en-tête. **[code]** [gui2/library/views.py l. 991-1000](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/library/views.py#L991-L1000)
- `gui.library_view.multisort([('#score', False), ('title', True)])` trie sur plusieurs
  critères. **[code]** [gui2/library/views.py l. 1002-1030](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/library/views.py#L1002-L1030)
- Écrire le score ne retrie ni ne redessine la liste : appeler
  `library_view.model().refresh_ids(ids)` puis trier. **[code]**
  [gui2/library/models.py l. 511-529](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/library/models.py#L511-L529)
- Le tri est enregistré dans l'état de la vue : sans restauration, Calibre peut rouvrir trié
  par score. Lire `library_view.get_state()['sort_history']` avant, le rendre à `multisort`
  en sortant. **[code]** [gui2/library/views.py l. 1063-1081](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/library/views.py#L1063-L1081), [gui2/library/views.py l. 1109-1116](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/library/views.py#L1109-L1116)

Ordre conseillé : valeurs ou marques, `refresh_ids`, recherche, tri.

### 2.3 Sélection et envoi

- L'envoi lit les lignes sélectionnées de `library_view` et les convertit en identifiants :
  le filtre et le tri ne le gênent pas. **[code]** [gui2/device.py l. 1507-1511](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/device.py#L1507-L1511),
  [gui2/device.py l. 1747-1749](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/device.py#L1747-L1749)
- Si le livre est déjà sur la liseuse, Calibre demande confirmation. **[code]**
  [gui2/device.py l. 1254-1288](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/device.py#L1254-L1288)
- À la fin, Calibre relance le tri et la recherche en conservant la sélection : la vue
  filtrée reste en place. **[code]** [gui2/device.py l. 1451-1460](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/device.py#L1451-L1460),
  [gui2/library/models.py l. 413-418](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/library/models.py#L413-L418)

## 3. Appel HTTP long

- `ThreadedJob(type_, description, func, args, kwargs, callback, …)` s'exécute dans un thread
  du processus principal. `func` reçoit `abort`, `log` et `notifications` en plus de ses
  arguments ; une exception signale l'échec. **[doc]** [gui2/threaded_jobs.py l. 33-64](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/threaded_jobs.py#L33-L64)
- On le lance par `gui.job_manager.run_threaded_job(job)` ; il apparaît dans la liste des
  tâches. **[code]** [gui2/jobs.py l. 295-297](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/jobs.py#L295-L297)
- **Le callback est appelé dans le thread de travail** : l'envelopper dans un `Dispatcher`.
  **[code]** [gui2/threaded_jobs.py l. 99-104](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/threaded_jobs.py#L99-L104). `Dispatcher` exécute l'appel dans le thread où
  il a été créé. **[doc]** [gui2/__init__.py l. 1120-1144](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/__init__.py#L1120-L1144). `InterfaceAction` fournit
  `self.Dispatcher`, déjà rattaché à l'action. **[code]** [gui2/actions/__init__.py l. 227-233](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/actions/__init__.py#L227-L233)
- Exemple complet dans Calibre : la génération de couvertures, avec `job.failed`,
  `gui.job_exception` et `job.result`. **[code]** [gui2/actions/llm_cover.py l. 132-154](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/actions/llm_cover.py#L132-L154)

```python
def actualiser(self):
    job = ThreadedJob(
        'lmelp-recommandations', 'Recommandations lmelp',
        charger_recommandations, (prefs['url_lmelp'],), {},
        self.Dispatcher(self.recommandations_recues),
    )
    self.gui.job_manager.run_threaded_job(job)

# Thread de travail : aucun widget ici
def charger_recommandations(url, abort=None, log=None, notifications=None):
    with urllib.request.urlopen(url, timeout=30) as reponse:
        return json.load(reponse)
```

- L'API de base de données (`new_api`) est documentée comme utilisable depuis plusieurs
  threads. **[doc]** [manual/db_api.rst l. 9](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/manual/db_api.rst?plain=1#L9). `set_marked_ids`, la recherche, le tri et tout widget
  appartiennent au thread de l'interface.
- `abort` n'interrompt pas un `urlopen` en cours : un délai court borne l'attente.
- Fermer Calibre pendant une tâche affiche « There are active jobs ». Ouvrir les préférences
  est refusé tant qu'une tâche tourne. **[code]** [gui2/ui.py l. 1566-1582](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/ui.py#L1566-L1582),
  [gui2/actions/preferences.py l. 95-98](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/actions/preferences.py#L95-L98). Un appel automatique au démarrage a donc un coût,
  faible mais visible.

## 4. Bouton et réglages

### 4.1 Bouton

- `action_spec = (texte, icône, infobulle, raccourci)` crée `self.qaction`, à connecter dans
  `genesis()`. **[doc]** [gui2/actions/__init__.py l. 142-148](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/actions/__init__.py#L142-L148),
  [manual/plugin_examples/interface_demo/ui.py l. 27-47](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/manual/plugin_examples/interface_demo/ui.py#L27-L47)
- `action_add_menu` ajoute un menu au bouton et `create_menu_action()` le remplit (par exemple
  « Actualiser », « Quitter la vue », « Réglages »). **[doc]**
  [gui2/actions/__init__.py l. 154-160](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/actions/__init__.py#L154-L160), [gui2/actions/__init__.py l. 309-354](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/actions/__init__.py#L309-L354)
- À la **première** installation par l'interface, Calibre demande dans quelles barres placer
  le bouton ; une mise à jour ne repose pas la question. **[code]**
  [gui2/preferences/plugins.py l. 494-534](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/preferences/plugins.py#L494-L534). `calibre-customize` ne fait pas ce choix : le bouton
  s'ajoute alors dans Préférences → Barres d'outils. **[code]** [customize/ui.py l. 1032-1048](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/customize/ui.py#L1032-L1048)
- La barre affichée **quand une liseuse est connectée est distincte** (`toolbar-device`) : le
  bouton doit être placé dans les deux. **[code]** [gui2/preferences/toolbar.py l. 304-315](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/preferences/toolbar.py#L304-L315)

### 4.2 Réglages

- `JSONConfig('plugins/lmelp')` est la voie recommandée ; `prefs.defaults[…]` fixe les valeurs
  par défaut. **[doc]** [manual/creating_plugins.rst l. 174-188](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/manual/creating_plugins.rst?plain=1#L174-L188),
  [manual/plugin_examples/interface_demo/config.py l. 13-21](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/manual/plugin_examples/interface_demo/config.py#L13-L21)
- Chaque affectation écrit le fichier JSON dans le dossier de configuration de Calibre, hors
  de la bibliothèque : il n'est ni dans la Copie Drive ni effacé par une mise à jour du
  plugin. **[code]** [utils/config.py l. 437-439](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/utils/config.py#L437-L439), [utils/config.py l. 313-320](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/utils/config.py#L313-L320)
- Muter une liste ou un dictionnaire déjà stocké n'enregistre rien : il faut réaffecter la clé
  (conséquence du même code).
- La fenêtre de réglages demande `is_customizable`, `config_widget` et `save_settings`.
  **[doc]** [manual/creating_plugins.rst l. 160-172](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/manual/creating_plugins.rst?plain=1#L160-L172)

## 5. Réagir aux événements

### 5.1 Démarrage et fermeture

| Moment | Méthode de `InterfaceAction` |
|---|---|
| Création de l'action, fenêtre incomplète | `genesis()` |
| Fenêtre prête, bibliothèque ouverte | `initialization_complete()` |
| Changement de bibliothèque | `library_changed(db)` |
| Fermeture | `shutting_down()` |

**[doc]** [gui2/actions/__init__.py l. 419-488](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/actions/__init__.py#L419-L488). Au moment d'`initialization_complete`, la
bibliothèque virtuelle de démarrage est déjà appliquée ; le pilote wifi démarre ensuite.
**[code]** [gui2/ui.py l. 506-508](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/ui.py#L506-L508), [gui2/ui.py l. 540-560](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/ui.py#L540-L560), [gui2/ui.py l. 576-581](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/ui.py#L576-L581)

### 5.2 Connexion de la liseuse

`from calibre.gui2.device import device_signals` donne deux signaux. **[doc]**
[gui2/device.py l. 1108-1127](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/device.py#L1108-L1127)

- `device_connection_changed(bool)` : connexion ou déconnexion. À la connexion, le contenu de
  la liseuse n'est **pas encore** connu.
- `device_metadata_available()` : émis une fois, après lecture de la liste des livres et
  rafraîchissement d'`ondevice`. **C'est le signal à utiliser.** **[code]**
  [gui2/device.py l. 1418-1449](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/device.py#L1418-L1449)

### 5.3 Fin d'un envoi

Aucun signal : `upload_books` crée une tâche dont le callback interne est
`self.books_uploaded`. **[code]** [gui2/device.py l. 1889-1912](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/device.py#L1889-L1912). En cas de succès, ce callback
met à jour la liste de la liseuse puis `ondevice`. **[code]** [gui2/device.py l. 1914-1955](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/device.py#L1914-L1955)

Deux façons de s'y accrocher :

1. **Comparer l'état après chaque tâche (à préférer)**. `gui.job_manager.job_done` est un
   signal émis à la fin de toute tâche ; il ne dit pas laquelle (il porte le nombre de tâches
   restantes). **[code]** [gui2/jobs.py l. 75-77](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/jobs.py#L75-L77), [gui2/jobs.py l. 200-222](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/jobs.py#L200-L222). Pour une tâche de
   liseuse, il part après le retour du callback, donc après la mise à jour d'`ondevice`.
   **[code]** [gui2/device.py l. 144-156](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/device.py#L144-L156), [gui2/__init__.py l. 1205-1222](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/__init__.py#L1205-L1222). Le plugin relance
   alors `ondevice:true and not tags:"=onkindle"`. Ce calcul est idempotent, et fonctionne
   aussi pour les livres arrivés autrement.
2. **Envelopper `gui.books_uploaded`**. L'attribut est lu à chaque envoi, et
   `gui.upload_memory[job]` contient les livres envoyés avant l'appel d'origine, qui le vide.
   Plus précis, mais dépend d'internes. **[code]** [gui2/device.py l. 1903-1918](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/device.py#L1903-L1918)

### 5.4 Changement d'une métadonnée

`gui.add_db_listener(callback)` transmet `(db, type, données)` par un signal Qt ;
`metadata_changed` porte le nom du champ et les livres touchés. Cela permettrait de réagir
quand `#read` est coché. **[code]** [gui2/ui.py l. 325-330](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/ui.py#L325-L330), [db/listeners.py l. 12-15](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/db/listeners.py#L12-L15),
[srv/library_broker.py l. 236-251](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/srv/library_broker.py#L236-L251)

## 6. Liseuse : Kindle sous KOReader, en wifi

- KOReader se connecte au pilote « SmartDevice App Interface » de Calibre, qui doit être
  démarré (option de démarrage automatique). **[code]**
  [devices/smart_device_app/driver.py l. 236-238](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/devices/smart_device_app/driver.py#L236-L238), [gui2/ui.py l. 624-630](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/ui.py#L624-L630)
- L'envoi natif emploie le même chemin que pour une liseuse USB ; le pilote envoie fichier et
  métadonnées. **[code]** [devices/smart_device_app/driver.py l. 1664-1700](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/devices/smart_device_app/driver.py#L1664-L1700). KOReader peut
  refuser un livre et renvoyer une erreur, qui fait échouer la tâche. **[code]**
  [devices/smart_device_app/driver.py l. 857-864](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/devices/smart_device_app/driver.py#L857-L864), [KOReader wireless.lua l. 670-678](https://github.com/koreader/koreader/blob/f2b9777d223179e4c208c2c845d1c6bf3d11d4f3/plugins/calibre.koplugin/wireless.lua#L670-L678)
- **Limite** : la tâche se termine quand Calibre a fini d'émettre. KOReader n'accuse pas
  réception du fichier complet : il affiche « Received file » de son côté. **[code]**
  [devices/smart_device_app/driver.py l. 869-881](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/devices/smart_device_app/driver.py#L869-L881), [KOReader wireless.lua l. 753-792](https://github.com/koreader/koreader/blob/f2b9777d223179e4c208c2c845d1c6bf3d11d4f3/plugins/calibre.koplugin/wireless.lua#L753-L792). La preuve la plus
  sûre reste la liste lue à la connexion suivante.
- `ondevice` est calculé en mémoire à partir de la liste de la liseuse : d'abord par UUID,
  sinon par titre et auteur. **[code]** [gui2/device.py l. 2196-2240](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/device.py#L2196-L2240)
- **Sans liseuse, `ondevice` est vide pour tous les livres.** **[code]**
  [gui2/device.py l. 1998-1999](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/device.py#L1998-L1999), [db/fields.py l. 524-536](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/db/fields.py#L524-L536)
- À la connexion, KOReader retire de sa liste les livres dont le fichier a disparu ; la version
  lue y ajoute les fichiers inconnus de son dossier de réception. **[code]**
  [KOReader metadata.lua l. 209-225](https://github.com/koreader/koreader/blob/f2b9777d223179e4c208c2c845d1c6bf3d11d4f3/plugins/calibre.koplugin/metadata.lua#L209-L225), [KOReader metadata.lua l. 229-265](https://github.com/koreader/koreader/blob/f2b9777d223179e4c208c2c845d1c6bf3d11d4f3/plugins/calibre.koplugin/metadata.lua#L229-L265), [KOReader metadata.lua l. 339-341](https://github.com/koreader/koreader/blob/f2b9777d223179e4c208c2c845d1c6bf3d11d4f3/plugins/calibre.koplugin/metadata.lua#L339-L341). Un livre
  hors de ce dossier est invisible pour Calibre.
- KOReader **ne synchronise pas l'état « lu »** : il ne déclare ni `isReadSyncCol` ni
  `isReadDateSyncCol`, que le pilote attend. `#read` reste donc à cocher dans Calibre.
  **[code]** [KOReader wireless.lua l. 518-538](https://github.com/koreader/koreader/blob/f2b9777d223179e4c208c2c845d1c6bf3d11d4f3/plugins/calibre.koplugin/wireless.lua#L518-L538), [devices/smart_device_app/driver.py l. 1336-1340](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/devices/smart_device_app/driver.py#L1336-L1340)
- Poser `onkindle` après l'envoi change `last_modified` : Calibre renverra les métadonnées du
  livre à la prochaine synchronisation, sans renvoyer le fichier (même mécanisme qu'en 1.2).
- Supprimer de la liseuse : `gui.remove_paths(chemins)` crée la tâche, KOReader efface le
  fichier. **[code]** [gui2/device.py l. 1464-1465](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/device.py#L1464-L1465), [KOReader wireless.lua l. 824-842](https://github.com/koreader/koreader/blob/f2b9777d223179e4c208c2c845d1c6bf3d11d4f3/plugins/calibre.koplugin/wireless.lua#L824-L842)

## 7. Écritures et synchronisation

- Calibre écrit `metadata.db` **au moment de la modification**, dans une transaction par lot,
  sans attendre la fermeture. **[code]** [db/backend.py l. 1642-1645](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/db/backend.py#L1642-L1645)
- Le code ne règle pas `journal_mode` ; le mode par défaut de SQLite n'utilise pas de fichier
  `-wal` séparé. Entre deux transactions, `metadata.db` est donc complet (déduction).
- Les OPF suivent, un livre toutes les deux secondes au mieux. **[code]**
  [db/backup.py l. 36-65](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/db/backup.py#L36-L65)

Rien dans Calibre n'impose donc de le fermer pour que le fichier soit à jour. Savoir si
Synology Drive recopie un fichier que Calibre tient ouvert relève de #546.

## 8. Tester, construire, installer, mettre à jour

### 8.1 Structure

Un plugin est un ZIP avec un `__init__.py` (métadonnées, sans import graphique), un fichier
vide `plugin-import-name-<nom>.txt` dès qu'il a plusieurs modules, et le module indiqué par
`actual_plugin`. **[doc]** [manual/creating_plugins.rst l. 20-27](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/manual/creating_plugins.rst?plain=1#L20-L27), [manual/creating_plugins.rst l. 64-78](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/manual/creating_plugins.rst?plain=1#L64-L78),
[manual/creating_plugins.rst l. 110-116](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/manual/creating_plugins.rst?plain=1#L110-L116). `minimum_calibre_version` refuse l'installation sur une
version trop ancienne. **[code]** [customize/zipplugin.py l. 358-361](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/customize/zipplugin.py#L358-L361)

### 8.2 Tests

- **Logique pure** (association des livres, calcul des écarts, règles de contrôle) : la mettre
  dans des modules sans import `calibre` ni Qt, testés par le `pytest` du dépôt. Le code source
  de Calibre exige **Python 3.14** : la CI du dépôt (3.11 et 3.12) ne peut pas l'importer.
  [pyproject.toml l. 5](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/pyproject.toml#L5). Ces modules doivent rester valides pour les deux versions.
- **Avec Calibre** : `calibre-debug script.py -- arguments` exécute un script dans le Python de
  Calibre. **[doc]** [manual/develop.rst l. 376-393](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/manual/develop.rst?plain=1#L376-L393). Les plugins installés y sont importables par
  `calibre_plugins.…`. **[code]** [debug.py l. 394-412](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/debug.py#L394-L412)
- `from calibre.library import db ; db('/chemin/copie').new_api` ouvre une bibliothèque sans
  interface : de quoi tester `set_field` et les recherches sur une copie. **[doc]**
  [manual/db_api.rst l. 9-17](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/manual/db_api.rst?plain=1#L9-L17). `marked` et `ondevice` dépendent de la vue ou de la liseuse : les
  marques se testent par `db(...)`, pas `ondevice`.
- `CALIBRE_CONFIG_DIRECTORY` isole les réglages et les plugins d'un profil de test ;
  `--with-library` ouvre une copie de la bibliothèque. **[doc]** [manual/customize.rst l. 38](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/manual/customize.rst?plain=1#L38),
  [gui2/main.py l. 63](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/main.py#L63)
- Interface : `calibre-debug -g` affiche les traces et les `print`. **[doc]**
  [manual/creating_plugins.rst l. 324-335](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/manual/creating_plugins.rst?plain=1#L324-L335). Aucun outil de test d'interface pour plugins n'est
  documenté.

### 8.3 Construction et installation

- Développement : `calibre-debug -s; calibre-customize -b dossier; calibre` ferme Calibre,
  construit, installe et relance. **[doc]** [manual/creating_plugins.rst l. 337-342](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/manual/creating_plugins.rst?plain=1#L337-L342)
- `-b` met **tout le dossier** dans le ZIP, sauf les dossiers de gestion de version : y placer
  les tests les embarquerait. **[code]** [customize/ui.py l. 1042-1046](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/customize/ui.py#L1042-L1046)
- ZIP déjà construit : `calibre-customize -a plugin.zip`, ou Préférences → Plugins → Charger un
  plugin depuis un fichier. **[code]** [customize/ui.py l. 1059](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/customize/ui.py#L1059),
  [gui2/preferences/plugins.py l. 337-384](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/preferences/plugins.py#L337-L384). N'importe quel outil peut produire ce ZIP : la CI
  n'a pas besoin de Calibre pour cela.
- L'installation copie le ZIP sous le nom du plugin et remplace l'ancien : la même opération
  sert de mise à jour, et un redémarrage est conseillé. **[code]** [customize/ui.py l. 669-685](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/customize/ui.py#L669-L685),
  [gui2/dialogs/plugin_updater.py l. 549-557](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/dialogs/plugin_updater.py#L549-L557)

### 8.4 Annonce des mises à jour

- Calibre compare les plugins installés à un index unique,
  `code.calibre-ebook.com/plugins/plugins.json.bz2`, par leur nom. **[code]**
  [gui2/dialogs/plugin_updater.py l. 83-84](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/dialogs/plugin_updater.py#L83-L84), [gui2/dialogs/plugin_updater.py l. 153-191](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/src/calibre/gui2/dialogs/plugin_updater.py#L153-L191)
- Un plugin absent de l'index n'est jamais signalé. Publier passe par le forum MobileRead.
  **[doc]** [manual/creating_plugins.rst l. 349-353](https://github.com/kovidgoyal/calibre/blob/5f88568e76616b494e9b746fd55c109a92de9de4/manual/creating_plugins.rst?plain=1#L349-L353)
- Choisir un nom unique : un homonyme dans l'index serait proposé comme mise à jour (déduction
  de la comparaison par nom).
- Le plugin peut comparer lui-même sa version à celle qu'annonce lmelp, puis afficher un lien.

## 9. À vérifier dans un vrai Calibre

Sur une **copie** de la bibliothèque et un profil `CALIBRE_CONFIG_DIRECTORY` séparé :

1. La version installée, et la présence des API citées dans cette version.
2. La colonne composite `is_marked()` : affichage, tri numérique, rafraîchissement après
   `set_marked_ids`, aspect des icônes de marque.
3. La création de la colonne par `CreateNewCustomColumn`, puis le redémarrage ; en option,
   l'effet de `library_moved` sur le même chemin.
4. L'envoi depuis la vue filtrée vers la Kindle Oasis : la vue et la sélection restent-elles,
   et `job_done` arrive-t-il après la mise à jour d'`ondevice` ?
5. Un envoi interrompu (mise en veille, coupure du wifi) : que dit `ondevice` ensuite ?
6. La correspondance des livres déjà sur la liseuse, et ce que contient le dossier de réception
   de KOReader.
7. L'appel HTTPS à lmelp depuis le Python fourni avec Calibre (certificat du NAS).
8. Le coût réel d'un recalcul avec une vraie colonne : nombre de livres modifiés, OPF réécrits,
   trafic Synology Drive.
9. L'exécution de `calibre-debug` dans la CI, sans écran.

## 10. Ce que cela change pour les tickets suivants

- **#549 (emplacement, installation)** : Calibre n'impose ni dépôt séparé ni outil de
  construction. lmelp ou une release GitHub peut fournir le ZIP ; l'annonce d'une nouvelle
  version est à la charge du plugin. Séparer logique pure et code Calibre conditionne les tests
  en CI.
- **#550 (vue)** : la vue est faisable dans la vraie liste avec l'envoi natif. À comparer dans
  le prototype : colonne écrite en base ou marques et colonne composite. Prévoir la restauration
  du tri et de la recherche, et le bouton dans les deux barres.
- **#551 (synchro)** : Calibre écrit sans attendre sa fermeture ; la question restante est
  celle de Drive (#546). Une colonne de score écrite en base ajoute des modifications à
  synchroniser.
- **#552 (gestes)** : les règles 0 et 0' ne s'évaluent qu'après `device_metadata_available` et
  avant la déconnexion. Poser `onkindle` après un envoi est faisable par comparaison d'état ;
  `lu` quand `#read` est coché l'est par `add_db_listener`. KOReader ne renseigne pas `#read`.
