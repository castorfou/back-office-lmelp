# Issue #562 — Vue « Mes recommandations » dans Calibre

Branche `562-vue-mes-recommandations-dans-calibre`, plugin 0.3.0. Suite de #561 (scores reçus
dans les réglages du plugin). Apparence : variante C du prototype (#550).

## Ce qui est livré

- **lmelp › Mes recommandations** réduit la vraie liste de Calibre aux 20 meilleurs livres
  non lus notés par au moins deux critiques ; une case ajoute ceux d'un seul critique.
- `plugin/regles/recommandations.py` : `choisir()`, `marque()`, `bandeau()`, sans Calibre ni Qt.
- `plugin/adaptateur/recommandations.py` (entrer, remplir, sortir), `bandeau.py` (le widget),
  `colonnes.py` (création et masquage des deux colonnes composites).
- `plugin/adaptateur/action.py` transmet les événements de Calibre à la vue.
- Aucun livre n'est modifié : le score passe par des marques de session.

## Pièges de Calibre 9.22 rencontrés

- `apply_state()` remet `allow_save_state` à `True` : le couper **après**, sinon les colonnes
  réduites sont enregistrées.
- `apply_state()` ne rend que trois niveaux de tri par défaut (`max_sort_levels`), et
  l'historique de tri garde les colonnes de la vue : il est réaffecté en sortant.
- En mode « surligner les résultats », une recherche ne filtre pas la liste.
- Une colonne nouvelle s'affiche d'office au redémarrage : le plugin la masque une seule fois.
- Après `create_custom_column()`, la colonne n'est utilisable qu'après un redémarrage. Tester
  `library_view.column_map`, pas les métadonnées.
- `shutting_down()` arrive avant l'enregistrement des colonnes, `library_about_to_change()`
  avant l'ouverture de l'autre bibliothèque : la vue se quitte à ces deux moments.
- `search.set_search_string()` prend le focus et remplace le texte : pendant la vue, passer par
  `library_view.model().search()` pour ne pas effacer ce que l'utilisateur tape.

## Banc d'essai

- `calibre.lancer()` peut être appelé plusieurs fois : la bibliothèque et les réglages restent,
  ce qui permet d'essayer un redémarrage.
- `essais/livres_inventes.py` décrit la bibliothèque factice et la réponse du faux lmelp.
- `essais/pilote/outils.py` : `photo(gui)` note tout ce que la vue doit rendre ; il suffit de
  comparer deux photos.
- Le journal d'une tâche échouée contient un « Traceback » en retrait : le banc ne retient que
  les erreurs en début de ligne.
- Une erreur à l'écriture des observations laissait Calibre ouvert jusqu'au délai : corrigé.
- Casser le plugin exprès a montré qu'un essai ne protégeait rien (changement de
  bibliothèque) ; il vérifie maintenant que rien ne passe dans la seconde bibliothèque.

## Limites

- Les scores sont reconnus par l'identifiant Calibre : valables pour la seule bibliothèque que
  lit lmelp.
- Un livre envoyé reste dans la vue tant qu'il n'a pas l'étiquette `onkindle`.
- L'envoi vers la liseuse n'est pas couvert par les essais automatiques ; l'utilisateur a essayé
  la vue dans son Calibre et l'a validée.
