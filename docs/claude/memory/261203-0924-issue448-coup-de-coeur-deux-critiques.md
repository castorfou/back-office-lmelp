# Issue #448 — Un coup de cœur de deux critiques compté comme deux livres

## Symptôme

Émission du 02/09/2012 : bandeau « Livres cités dans l'avis critique (9) ≠ Livres liés à
cet épisode en base (8) », « Sans match: 1 » sur « Yannick Grannec - La déesse des petites
victoires », pastille rouge, et la ligne de Jean-Louis Ezine sans lien vers le livre.

## Cause

La section 2 du résumé (prod, épisode `6b0c6c47d68e758e20ad94b5`) cite le même livre sur
deux lignes, une par critique, avec une casse différente :

- « La Déesse des petites victoires » — Olivia de Lamberterie
- « La déesse des petites victoires » — Jean-Louis Ezine

Le résumé est juste (un avis par critique). Mais tout ce qui comptait les « livres cités »
utilisait le titre brut `livre_titre_extrait` :

- `AvisExtractionService._extract_unique_books_from_avis()` dédoublonnait sur
  `(titre, auteur)` bruts → 9 livres. `match_livres()` (un livre Mongo matché une seule fois,
  Issue #185) donnait le livre à la première ligne ; la seconde ne trouvait plus de livre
  libre → `livre_oid` None.
- Trois recomptages depuis les avis stockés faisaient de même : `_calculate_emission_badge_status()`
  et `GET /api/avis/by-emission/{id}` dans `src/back_office_lmelp/app.py`,
  `StatsService._count_emissions_with_problems()` dans
  `src/back_office_lmelp/services/stats_service.py`.

## Correction

Deux fonctions module dans `src/back_office_lmelp/services/avis_extraction_service.py` :

- `cle_titre_cite(titre)` = `normalize_for_matching(titre)` (casse, accents, ligatures,
  apostrophes/tirets typographiques) ;
- `cle_livre_cite(titre, auteur)` = clé normalisée du couple.

Utilisées dans `_extract_unique_books_from_avis()` (première graphie gardée comme
représentant), `resolve_avis()` (index `matches_par_cle` construit depuis `livre_matches`,
pour que tous les avis d'un même livre reçoivent son `livre_oid`), les stats de
`resolve_entities_with_stats()`, et les trois recomptages ci-dessus.
`livres_summary_sans_match` garde la graphie d'origine pour l'affichage.

Pas de migration : les avis déjà stockés gardent `livre_oid` None tant que l'extraction des
avis de l'émission n'est pas relancée (bouton existant).

## Tests

`tests/test_avis_extraction_coup_de_coeur_double.py` : résumé réel du 02/09/2012 (abrégé) +
les 8 titres réels de la prod → 8 livres cités, 0 sans match, même `livre_oid` pour les
deux avis Grannec ; puis un test par recomptage (pastille `perfect`, stats `by-emission`,
compteur dashboard à 0). Vérifié aussi en lecture seule sur la prod : 8/8, phase 1 ×7,
phase 3 ×1, 0 sans match.

## Points à retenir

- Tout nouveau code qui compte ou dédoublonne des livres cités d'un résumé doit passer par
  `cle_titre_cite()` / `cle_livre_cite()` (règle ajoutée dans `CLAUDE.md`).
- Les `ObjectId` en dur dans les tests déclenchent detect-secrets : ajouter
  `# pragma: allowlist secret`.
- Le déploiement prod (NAS) suit `:latest`, publié seulement depuis `main` : valider en prod
  implique de merger.

## Documentation

- `docs/user/emissions.md` : section « Un livre cité sur plusieurs lignes ».
- `CLAUDE.md` : paragraphe « One book can fill several summary rows ».
