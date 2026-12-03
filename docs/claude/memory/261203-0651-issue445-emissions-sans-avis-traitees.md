# Issue #445 — Doublon entre « Avis critiques sans analyse » et « Émissions sans avis »

## Problème

Une émission dont l'épisode n'était pas encore passé par Livres et Auteurs apparaissait
dans deux tuiles du dashboard : « Avis critiques sans analyse » (épisode avec résumé, sans
entrée `livresauteurs_cache`) et « Émissions sans avis » (émission sans document `avis`).

## Règle retenue

« Émissions sans avis » compte une émission seulement si :
- elle n'a aucun `avis` ;
- son épisode a au moins une entrée `livresauteurs_cache`, et toutes sont au statut
  `mongo`. C'est ce statut que Livres et Auteurs affiche « ✅ Traité »
  (`frontend/src/views/LivresAuteurs.vue:388`).

La pastille ⚪ de la page Émissions (`_calculate_emission_badge_status()` dans
`src/back_office_lmelp/app.py`) ne change pas : elle signifie toujours « aucun avis
extrait ». Le compteur ⚪ de la page Émissions peut donc dépasser la tuile. C'est un
choix de l'utilisateur.

## Implémentation

- `StatsService._count_emissions_sans_avis()` (`src/back_office_lmelp/services/stats_service.py`)
  calcule en deux étapes :
  - le pipeline `emissions` (`$lookup avis` par `localField` sur `_id` converti en String,
    `$match avis_count == 0`) se termine par `$project episode_id` au lieu de `$count` ;
  - les épisodes traités valent
    `distinct("episode_oid") − distinct("episode_oid", {"status": {"$ne": "mongo"}})`
    (des Strings) ;
  - la fonction compte les émissions dont `str(episode_id)` est un épisode traité.
- Tooltip de la tuile mis à jour dans `frontend/src/views/Dashboard.vue`.
- L'invalidation du cache dashboard couvre déjà `livresauteurs_cache`
  (`dashboard_stats_invalidation_listener.py`).

## Pièges

- **mongomock ne gère pas `$lookup` avec `let`/`pipeline`** (`NotImplementedError`).
  Pour garder le calcul testable sur mongomock, éviter le `$lookup` à `let` (nécessaire
  pour un `$toString` côté collection jointe) et finir le calcul en Python avec des
  `distinct()`.
- La base locale ne contient aucune émission sans avis : la tuile y vaut 0 avant comme
  après. Le cas se vérifie en prod.

## Tests

- `tests/test_emissions_sans_avis_traitees.py` (nouveau) : mongomock, documents au format
  réel (`episode_id` ObjectId, `episode_oid` / `emission_oid` String). Il couvre :
  - émission traitée → comptée ;
  - sans cache → non comptée ;
  - cache partiel → non comptée ;
  - avec avis → non comptée ;
  - un mélange des cas précédents.
- Supprimés car obsolètes, ils mockaient `aggregate → [{"total": N}]` :
  - `test_count_emissions_sans_avis_should_calculate_badge_when_not_persisted` dans
    `tests/test_emissions_badge_stats.py` ;
  - `test_uses_aggregation_pipeline` dans `tests/test_stats_service_performance.py`.
