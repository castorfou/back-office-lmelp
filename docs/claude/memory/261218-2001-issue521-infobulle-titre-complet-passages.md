# Issue #521 — titre complet dans l'infobulle des cartes de Passage

## Problème
Sur la page Correction des passages, le titre d'un livre est tronqué sur sa carte
(`.carte .t`, `text-overflow: ellipsis`). L'infobulle n'indiquait que l'action du clic :
le titre entier n'était lisible nulle part sur la carte.

## Correction
`frontend/src/components/correction-passages/TranscriptionPassages.vue` : le `:title` du
`<span class="t">` donne le titre complet, un retour à la ligne (`\n`, rendu par l'infobulle
native), puis l'action (« Amener le texte au début de ce Passage », précédée de « Titre du
résumé, livre à valider · » quand le Passage n'a pas de `livre_id`).

## Test
`frontend/src/views/__tests__/CorrectionPassages.spec.js` : égalité exacte de l'attribut
`title`, pour un livre en base et un livre à valider.

## À retenir
Un élément tronqué par ellipsis dont le `title` sert à décrire une action doit aussi porter
le texte complet dans cette infobulle.
