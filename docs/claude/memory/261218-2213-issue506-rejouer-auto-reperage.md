# Issue #506 : rejouer l'auto-repérage d'une émission

## Besoin

Un Passage supprimé ou remis « à placer » protège son livre : `recalculer()` ne le refait
pas, même quand les Segments ont été remplacés depuis (audio tronqué puis retranscrit).

## Ce qui est fait

- `CorrectionPassages.rejouer(episode_oid)` (`src/back_office_lmelp/services/passages_service.py`) :
  refuse sans Segments (rien n'est supprimé), supprime les documents `supprime: true` (dont
  `a_placer`), appelle `recalculer()`, puis `_devalider_et_relire()`.
- `POST /api/episodes/{episode_id}/passages/rejouer`, sans body.
- `passages_de()` marque `a_placer` dans `sans_passage` : sans ce champ, la page ne distingue
  pas un livre remis à placer d'un livre jamais repéré.
- Un seul bouton « 🔄 Rejouer l'auto-repérage », dans
  `frontend/src/components/correction-passages/BoutonValidation.vue` (donc sur « Correction des
  passages » et « Livres & Auteurs »). La barre passe à la ligne, alignée à droite
  (`margin-left: auto`).
- Le résumé de la barre et le bouton de validation accordent aussi au pluriel (plus de « (s) »),
  et « livre sans Passage » est tu quand il n'y en a aucun.
- La confirmation est composée par `rejouer()` dans
  `frontend/src/services/correctionPassages.js`.

## Décisions de l'utilisateur

- La variante « Repartir de zéro » (tout recalculer sauf les figés), pourtant prévue au brief,
  est abandonnée : supprimer un Passage puis rejouer suffit.
- À l'écran, on dit « auto-repérage » et « rejouer » (terme ajouté à `CONTEXT.md`) ; le code
  garde « repérage ».
- Confirmation courte, sans « (s) » : accord au pluriel, un compteur nul n'est pas affiché.

## Enseignements

- **Libellés** : « Reprendre », « Repartir de zéro », « rendus au repérage » / « repérés de
  nouveau » (deux formules pour la même chose) n'ont pas été compris. Un libellé ou un message
  de confirmation emploie un mot par action et dit ce que ça change pour l'utilisateur.
- **Bouton cliqué pendant le réglage d'une poignée de la frise** : le `pointerdown` enregistre
  la borne avant le `click`. Tout message calculé à partir de l'état doit attendre cet
  enregistrement (`enregistrementPoignee`).
- **Services de dev et pytest** : lancer `start-dev.sh` pendant la suite backend fait échouer
  les tests protégés par `_protect_real_dev_ports_file` (`.dev-ports.json` modifié).
- **Fixtures importées d'un autre module de test** : `ruff --fix` les supprime (F811) ; il faut
  `# ruff: noqa: F811` sur une ligne seule, sans texte après le code.

## Tests

- `tests/test_api_passages_rejouer.py` : routes réelles sur mongomock.
- `frontend/src/views/__tests__/CorrectionPassages.spec.js` : « relancer l'auto-repérage ».
