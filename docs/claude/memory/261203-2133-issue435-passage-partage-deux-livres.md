# Issue #435 — Passage partagé : deux livres présentés d'un seul tenant

Branche `435-passage-partagé-deux-livres-présentés-dun-seul-tenant` (aucun commit au moment de
l'écriture : tout le travail est dans l'arbre de travail).

## Problème

Un critique présente parfois deux livres d'un seul tenant (28/06/2015 : « Le parapluie de
Simon Leys » + « Quand vous viendrez me voir aux antipodes » ; 09/12/2012 : trois Grossman).
Le modèle interdisait le recouvrement : le repérage donnait au premier livre un Passage d'une
phrase (« Michel. », ~0,5 s) collé au suivant.

## Décisions prises avec l'utilisateur

- Partage automatique quand un Passage repéré dure < 2 s (`PARTAGE_AUTO_MS`) et touche le suivant.
- Lien manuel = union des deux Passages.
- Délier = **couper le Passage partagé en deux à la phrase la plus proche du milieu** : les livres
  se répartissent le temps (pas de retour « à placer »).
- ✕ sur un Passage partagé supprime tous les livres du groupe (restauration du groupe en un clic).
- La chaîne n'est affichée que s'il n'y a **aucun trou** entre deux Passages.

## Modèle (collection `passages`)

- Le livre qui renvoie (« suiveur ») garde son document avec `partage_avec` (titre du résumé de
  la référence) et `partage_rang` (ordre), plus une **copie** de `debut_ms`/`fin_ms`/`fige` de la
  référence, resynchronisée après chaque écriture (`PassagesService.synchroniser_partages`).
  Les lecteurs (fiches, livres-auteurs, export lmelp-mobile qui lit MongoDB directement) voient
  donc un Passage ordinaire : contrat castorfou/lmelp-mobile#195 inchangé.
- La référence est la dernière carte du groupe ; elle n'est jamais elle-même suiveuse.
- Référence disparue (titre écarté, recalcul) : le suiveur perd `partage_avec`, garde ses bornes.

## Backend

- `src/back_office_lmelp/services/passages_service.py` : `_partager_les_appels()` (appelé par
  `recalculer()`), `synchroniser_partages()`, `passages_de()` (renvoie `partage_avec` = id de la
  référence, y compris dans `supprimes`). `CorrectionPassages` : `_visibles()` exclut les suiveurs,
  `_reference()` redirige déplacer/figer/occuper vers la référence, `lier()` (refus si trou ≥
  `TOLERANCE_CONTACT_MS`, figé, déjà suiveur, dernier), `delier()` (coupe à `_milieu`, refus si
  figé ou trop court), `supprimer`/`restaurer`/`remettre` agissent sur tout le groupe.
- `src/back_office_lmelp/app.py` : `POST /api/passages/{id}/lier` et `/delier`.
- Tests : `tests/test_passages_partages.py` (auto-partage sur le cas 28/06/2015, rafale de 3,
  propagation des bornes/figer, suppression/restauration de groupe, lier/délier, trou refusé).

## Frontend

- `frontend/src/services/correctionPassages.js` : `visibles()` (références seules), `cartes()`,
  `jonction()`, `lier`/`delier`/`basculerChaine`, `titreBloc`, `supprimesAffiches`.
- `frontend/src/services/api.js` : `passagesService.lier/delier`.
- `frontend/src/services/lecteurPassages.js` : « Suivant » saute les extraits de mêmes
  épisode et bornes.
- `frontend/src/components/correction-passages/FriseApercu.vue` : un bloc, un livre par ligne.
- `frontend/src/components/correction-passages/TranscriptionPassages.vue` : une carte par livre,
  contrôles et bornes seulement sur la dernière carte du groupe ; icône de chaîne SVG (Lucide,
  ISC) verticale à cheval sur la jonction à 80 % de la largeur ; **même icône** liée (pastille
  bleue, icône blanche) ou déliée (pastille blanche, icône gris clair).

## Pièges rencontrés

- Une icône de chaîne « brisée » dessinée à la main (étincelles, zigzag, 3 maillons) a été
  refusée trois fois (« visage avec de grandes oreilles », trop haute) : réutiliser l'icône
  existante en changeant seulement la couleur a été la bonne solution.
- Le contour de sélection (`box-shadow`) de chaque carte se répétait entre cartes liées : pour un
  groupe, ne le dessiner que sur le pourtour (`.carte.choisi.groupe-haut/-bas`, idem `.fige`).
- Le conteneur `aside` défile (`overflow-y: auto`) et rogne les `box-shadow` qui débordent :
  il lui faut un `padding` de 3 px, sinon la barre du haut de la première carte disparaît.
- `pkill -f` avec un motif présent dans sa propre ligne de commande tue le shell de l'outil Bash.
- Le backend n'a pas de rechargement à chaud : redémarrer après chaque changement Python.

## Reste à faire (workflow /fix-issue)

Docs (`CONTEXT.md` : un Passage peut valoir pour plusieurs livres ; `docs/dev/database.md` :
`partage_avec`, `partage_rang`, synchronisation, API lier/délier ; doc utilisateur de la
correction des passages), `CHANGELOG.md` « Non publié », commit + push, `mkdocs build --strict`,
CI, PR. Ne pas committer `.dev-ports.json`.
