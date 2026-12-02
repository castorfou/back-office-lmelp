# Issue #444 — Correction des passages : imperfections UX

## Contexte

Dix retours UX sur la correction des Passages, relevés dans deux pages : « Correction des
passages » et la section « Écouter l'émission » de Livres et Auteurs. **Les deux pages
partagent un seul module** : `TranscriptionPassages.vue` (cartes, texte, « À placer »),
`FriseApercu.vue` (frise, poignées) et le store `frontend/src/services/correctionPassages.js`.
Livres et Auteurs l'embarque via `frontend/src/components/correction-passages/EcouteEmission.vue`.
Toute correction du module vaut donc pour les deux pages.

Diagnostic du « bord déplacé tout seul » (borne de fin de « La Petite Foule » modifiée en
remettant à placer le livre suivant) : le bloc suivant était si court que ses poignées
(12 px) le recouvraient ; en voulant glisser le bloc, on attrapait la poignée de frontière
et le clic suivant l'enregistrait. Le zoom et le figeage traitent ce cas.

## Backend — `src/back_office_lmelp/services/passages_service.py`

- **Titre et auteur en base** : `passages_de()` rend, pour un livre lié (`livre_id`), le
  titre de `livres` et le nom de `auteurs` (`_livres_en_base()`, une requête par
  collection), et `titre_resume` (titre du résumé). En base, le Passage garde le titre du
  résumé : c'est lui qui l'identifie (`_cle()`). Vaut pour `passages`, `sans_passage` et
  `supprimes`. Un Passage auto repéré avant la validation n'a pas de `livre_oid` stocké :
  le livre est retrouvé à la lecture (`_noms_des_livres()`).
- `deposer()` reconnaît un livre par son titre en base **ou** son `titre_resume`, et stocke
  le titre du résumé.
- **Statut `en_cours`** (pastille 🔵) : `_statut(valide, corrigee)` ; une émission est
  corrigée si un Passage est `corrige` ou supprimé (remis à placer compris). Rendu par
  `statuts()` (via `distinct("episode_oid", …)` sur `passages`) et par `passages_de()`
  (champ `statut`).
- **Trous de début et de fin** : `CorrectionPassages._trous()` ajoute `[0, 1er début]` et
  `[dernière fin, fin de la dernière phrase]` (fin du dernier Segment stocké : les Segments
  « ... » sont écartés à l'enregistrement). `deposer()` l'utilise ; `occuper("tout")`
  s'étend jusqu'à 0 / la fin de l'émission sans voisin.
- **Figer** : champ `fige` ; `figer()` / `defiger()` (`_fixer()`), figer passe le Passage
  en `corrige` mais ne retire pas la validation. `_non_fige()` refuse `_deplacer`,
  `supprimer`, `remettre`, `occuper` sur un Passage figé. Dans `_deplacer()`, un voisin figé
  ne suit jamais : refus s'il serait chevauché, sinon un trou s'ouvre. `restaurer()` calcule
  ses corrections avant d'écrire : un Passage figé n'est pas coupé, c'est le restauré qui
  s'arrête (refus si les deux sont figés).
- Endpoints `POST /api/passages/{id}/figer` et `/defiger` (`app.py`, via `_corriger_passage()`).

## Frontend

- `correctionPassages.js` :
  - `trous()` avec `trou-debut` / `trou-fin`, **jamais `long`** (générique et fin
    d'émission sont normaux) ; `finEmission()` = fin du dernier Segment, comme le serveur.
  - `poignees()` : pas de frontière partagée contre un Passage figé ; la borne du voisin
    libre garde une poignée `debut`/`fin` bornée par le figé, et le figé n'en a aucune.
  - `heuresPossibles()` : une poignée `debut` va **jusqu'à** `min` (fin du précédent), une
    `fin` jusqu'à `max` (début du suivant) : le trou se referme. Une frontière reste
    exclusive (elle ne vide pas un Passage).
  - `basculerFige()`, lecteur `lecteur.passage` + `basculerPassage()` / `passageEnLecture()`
    (▶ devient ⏸, reprise dans le Passage après une pause).
  - `appliquer()` prend `data.statut`.
- `TranscriptionPassages.vue` : auteur devant le titre (`.auteur`, petit, non gras), 🔓/🔒
  dans l'en-tête de carte, bouton `[data-test="lire-passage"]` ▶/⏸, ⤴ (remettre à placer)
  et ✕ gris (supprimer) ; un Passage figé n'a ni 📍, ni ⤴, ni ✕.
- `FriseApercu.vue` : fenêtres « Émission · 20 · 10 · 5 min » ; zoomée, `.piste` et
  `.graduations` font `durée / fenêtre × 100 %` dans `.defilement` (overflow-x) ; centrage
  sur le Passage choisi, suivi de la tête de lecture ; bulle de poignée positionnée en px
  (`bulleX`, tient compte du défilement) ; trous identifiés `data-trou-frise` ; bloc figé
  non glissable.
- `BoutonValidation.vue` (nouveau) : résumé + « ✅ Valider les Passages », utilisé par
  `CorrectionPassages.vue` et `EcouteEmission.vue`.
- `CorrectionPassages.vue` : pastille `passages_en_cours` (🔵, `EpisodeDropdown.vue`),
  compteur ; Précédent = émission plus ancienne (liste triée du plus récent au plus ancien).

## Pièges rencontrés

- **Tests Vitest de pages montées jamais démontées** : `FriseApercu` écoute `keydown` sur
  `window` ; chaque page restée montée traitait la touche, la poignée avançait d'un pas par
  page. Une borne exclusive masquait ce défaut jusqu'à ce que la borne devienne atteignable.
  `CorrectionPassages.spec.js` démonte maintenant chaque page (`afterEach`).
- Les mocks doivent garder `statut` cohérent avec `valide` (la fixture le dérive), et
  `getStatuts` cohérent avec `getCorrectionEpisode` : la page reprend le statut renvoyé
  par l'émission ouverte.
- Avec les trous de bord, `.frise .trou` / `.trou-entete` ne désignent plus le trou entre
  deux livres : cibler `[data-trou-frise="trou-<id>"]` / `[data-trou="trou-<id>"]`.

## Tests

- `tests/test_api_passages_correction.py` : titre/auteur en base, dépôt par titre en base,
  `en_cours`, trous de début et de fin, `occuper tout` jusqu'à la fin, figer/défiger, voisin
  figé (trou / refus), actions refusées, restaurer contre un figé, trou refermé.
- `frontend/src/views/__tests__/CorrectionPassages.spec.js` (bloc « Issue #444 ») et
  `frontend/tests/integration/LivresAuteurs.passages.test.js` (Valider dans la section).
