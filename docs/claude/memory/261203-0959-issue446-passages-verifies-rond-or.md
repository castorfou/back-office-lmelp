# Issue #446 — Rendre visibles les Passages vérifiés

## Besoin

Les Passages audio peuvent être confirmés à la main de deux façons (issue #444) :
l'émission entière validée (`episodes.passages_valides_le`) ou un Passage figé
(`passages.fige`). Rien ne le montrait sur les pages de consultation (Émission, Livre),
et le lecteur proposait toujours de signaler un Passage mal découpé.

## Règle métier

Un Passage est **vérifié** s'il est figé **ou** si son émission est validée.

## Implémentation

### Backend
- `src/back_office_lmelp/services/passages_service.py`, `passages_de()` : chaque Passage
  rendu porte `verifie = bool(stocke.get("fige")) or episode["valide"]`. Aucune requête en
  plus : `_episode()` lisait déjà `passages_valides_le`.
- `passages_du_livre()` réutilise `passages_de()` : `GET /api/livres/{id}/passages` porte le
  champ sans autre changement.

### Frontend
- `frontend/src/components/PassageBouton.vue` : classe `verifie` → rond bleu rempli d'or vif
  (`#ffd700`) ; au survol ou en lecture, fond bleu et icône dorée. Infobulle suffixée
  « — Passage vérifié » (computed `titre`). Le composant sert `AvisTable.vue` (page Émission,
  deux tableaux) et `LivreDetail.vue` : aucune page à modifier.
- `frontend/src/components/PassageDock.vue` : `SignalerPassage` affiché seulement si
  `!p.verifie` ; sinon étiquette `.dock-verifie` « ✓ Passage vérifié » (pastille dorée bord bleu).

## Choix validés avec l'utilisateur
- Iconographie : maquette de 5 teintes d'or rendue via Playwright (page `data:` URL) ;
  retenu « or vif » `rgb(255,215,0)`.
- Page Émission : ronds dorés seulement, pas de bandeau « émission validée ».
- Lecteur : ⚠️ masqué sur un Passage vérifié.

## Tests
- `tests/test_api_passages_ecoute.py` (mongomock branché sur le vrai service, fixture
  `episode` avec le témoin du 15/11/2026) : émission validée → tous vérifiés ; un seul
  Passage figé → seul lui vérifié ; endpoint livre porte `verifie`.
- `frontend/src/components/__tests__/PassageLecteur.spec.js` : classe et infobulle du rond ;
  dock sans `.sig-btn` et avec `.dock-verifie` pour un Passage vérifié, l'inverse sinon.

## Hors périmètre (suite)
- lmelp-mobile lit Mongo de son côté : même règle et même iconographie à reporter (issue à
  créer dans `castorfou/lmelp-mobile`).
- Inventaire des pages qui présentent des livres, pour un futur bouton lecture : Palmarès,
  OnKindle, Mes recommandations, Auteur, Critique, Calibre, Recherche, Livres et Auteurs.
  Hors contexte d'émission, un livre peut avoir plusieurs Passages : choisir lequel lire.

## Pièges rencontrés
- `pgrep -f start-dev.sh` attrape aussi le shell de l'outil Bash qui contient la chaîne dans
  sa ligne de commande : `kill $(pgrep -f ...)` tue son propre shell (exit 144). Préférer le
  PID exact donné par `.claude/get-services-info.sh`.
- Playwright MCP ne peut écrire des captures que sous le repo (`.playwright-mcp/`), pas dans
  le scratchpad `/tmp`.
