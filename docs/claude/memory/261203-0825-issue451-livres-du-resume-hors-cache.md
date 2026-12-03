# Issue #451 — Livre du résumé hors cache, coup de cœur entre parenthèses, poignée

## Contexte (données de prod lues en lecture seule)

Émission du 06/09/2026 (`6a9d98080653c80b881510be`) : la correction des passages
montrait « Lucie Rico — Un autre pareil » à placer et perdait « Derf Backderf — Les
Dissidents ».

- « Un autre pareil » est une ligne inventée par le LLM (à partir de « Enquête à nul
  autre pareil »). Elle avait été supprimée du cache Livres et Auteurs en septembre
  (#303, bouton 🗑️), **avant** le registre `livres_ecartes` (#380). Le registre restait
  vide, donc le titre revenait partout où l'on relit le résumé.
- « Les Dissidents » est un coup de cœur dont la cellule Critique vaut « (Animateur,
  nom non précisé) ».

En tirant ce fil, quatre défauts sont apparus, tous liés à un **livre du résumé sans
entrée de cache** (cache partiel complété par `GET /api/livres-auteurs`).

## Corrections

1. **Coup de cœur entre parenthèses** (`livres_du_resume()`,
   `src/back_office_lmelp/utils/reperage_passages.py`) : une critique entre parenthèses
   ne fait sauter la ligne que si son titre est déjà un livre du résumé (« (Déjà dans le
   programme principal) »). Sinon le livre est gardé avec `critique=""`.
2. **Pastille de Livres et Auteurs** (`get_episodes_with_reviews`,
   `src/back_office_lmelp/app.py`) : `has_incomplete_books` vaut aussi vrai si un livre du
   résumé est absent du cache. Le calcul est commun avec la page :
   `BooksExtractionService.books_missing_from_partial_cache(avis_critiques, cached)`,
   seulement si le résumé compte plus de livres que le cache, titres écartés exclus.
3. **Tuiles du dashboard** (`StatsService`) : `_episodes_avec_livres_hors_cache()` (des
   String `episode_oid`).
   - « Avis critiques sans analyse » compte aussi ces épisodes.
   - « Émissions sans avis » (#445) les exclut.

   Une émission n'est jamais dans deux tuiles : choix de l'utilisateur.
4. **Valider un livre sans entrée de cache** (`handle_book_validation()`,
   `src/back_office_lmelp/services/collections_management_service.py`) : la validation
   créait le livre en base, ne trouvait aucune entrée de cache à passer en `mongo`,
   répondait 200, et le livre revenait « à valider ».
   - Elle crée désormais l'entrée (`create_cache_entry`, titre **du résumé**) puis suit le
     chemin normal (`mark_as_processed`, etc.).
   - La requête `ValidateSuggestionRequest` porte `titre_resume`, `auteur_resume` et
     `programme`, envoyés par `LivresAuteurs.vue` (le formulaire envoie le titre saisi).
   - Les trois chemins (suggestion, ajout manuel, traitement auto) passent par cette
     fonction.
5. **Bouton Babelio d'une ligne** (`BiblioValidationCell.vue`) : le « ↻ » devient un vrai
   bouton « 🔍 Babelio » (« ↻ Réessayer » après une erreur ou un 403).
   - Il est grisé sans cookie frais (`babelio-usable`, `babelio-hint`).
   - `before-validate` = `probeBabelioForRow()` (essai TCP, bandeau du ban IP) : le même
     garde-fou que « Valider avec Babelio ».
6. **Poignée** entre la liste des livres et la transcription (`TranscriptionPassages.vue`,
   partagé par Correction des passages et Écouter de Livres et Auteurs).
   - Glisser au pointeur, bornes 220 px à 60 % de la zone, double-clic pour revenir à
     345 px.
   - Largeur retenue dans `localStorage` (`correctionPassages.largeurLivres`).

## Pièges

- **Deux tests encodaient le défaut.**
  - `tests/test_cache_id_null_bug.py` vérifiait que `mark_as_processed` n'était pas
    appelé quand `cache_id` est null : test renommé et inversé.
  - `tests/test_validation_status_update.py` patchait
    `collections_management_service.livres_auteurs_cache_service`, alors que le service
    est importé localement. Le bon chemin est
    `back_office_lmelp.services.livres_auteurs_cache_service.livres_auteurs_cache_service`.
- **Un test de stats mocke les collections à la main** (`type("MockCollection", ...)`,
  avec seulement `distinct`). Il faut lui ajouter un `find` vide dès qu'un calcul lit le
  résumé.
- **Mesure de l'effet de la pastille sur la base entière** (script en lecture seule) :
  - en prod, 2 épisodes verts sur 249 passent au rouge : le 06/09/2026 et le 12/02/2024
    (« aucun | aucun », épisode masqué) ;
  - en local, le 21/01/2018 passe au rouge : « Betty Book » existait en base (BettieBook)
    sans entrée de cache.
- Données de prod : il reste à écarter « Un autre pareil » (🗑️) une fois déployé. Le
  recalcul des Passages repère alors « Les Dissidents ».

## Tests

- **Backend** :
  - `tests/test_reperage_passages.py` (critique non nommée, doublon) ;
  - `tests/test_episodes_livres_du_resume_hors_cache.py` (pastille) ;
  - `tests/test_tuiles_livres_hors_cache.py` (tuiles, mongomock) ;
  - `tests/test_validation_livre_hors_cache.py` (création de l'entrée de cache).
- **Frontend** :
  - `CorrectionPassages.spec.js` (bloc « Issue #451 », poignée) ;
  - `tests/unit/BiblioValidationCell.test.js` (garde-fou et style) ;
  - `LivresAuteurs.babelioIpBan.test.js` (`probeBabelioForRow`) ;
  - `LivresAuteurs.test.js` (props de la cellule, requête de validation).
