# Issue #447 — URL Babelio vidée qui revient, et fusion d'auteur à tort

## Cas réel

Émission du 09/12/2012, « Petite leçon d'astrologie, avec Marilyn, Proust et les autres »
(Marco Pesatori). Babelio proposait la page d'un autre livre : « Emilio ou la petite leçon de
littérature » (Christophe Donner, `/livres/Donner-Emilio-ou-la-petite-lecon-de-litterature/193347`).
L'utilisateur a vidé le champ URL dans la modale de validation et saisi auteur/titre : l'URL est
revenue. Lu en prod :

- le livre portait l'URL de Donner et était rattaché à **Christophe Donner** ;
- l'auteur Marco Pesatori avait **disparu** (fusionné dans Donner) ;
- le cache pointait vers l'auteur supprimé et gardait l'URL de Donner ;
- la page Couvertures affichait la carte « titre ne correspond pas ».

## Trois causes

1. **Front** — `addBabelioFields()` (`frontend/src/views/LivresAuteurs.vue`) faisait
   `pasted || book.babelio_url` : champ vidé ⇒ URL de la suggestion renvoyée, avec son
   `babelio_publisher`. Depuis #339 le champ est pré-rempli avec `book.babelio_url`, il est donc
   la seule source. Le test « sans URL collée, envoie l'URL de la suggestion » encodait le bug ;
   il vérifie maintenant que l'URL laissée dans le champ est envoyée.
2. **Backend** — `_enrich_livre_from_babelio_page()` (`src/back_office_lmelp/app.py`) contrôlait le
   titre de la page seulement pour la couverture (et seulement si le livre n'en avait pas), puis
   posait **toujours** l'URL auteur lue sur la page. `_merge_if_author_url_taken()` (#406) a alors
   absorbé Pesatori dans Donner. Désormais la page est toujours lue via
   `fetch_cover_url_from_babelio_page(expected_title=...)` (cache disque) ; un `TITLE_MISMATCH`
   arrête tout : ni couverture, ni URL auteur, donc pas de fusion.
3. **Cache** — `handle_book_validation()` (`services/collections_management_service.py`) : sans
   `babelio_url`, appelle `livres_auteurs_cache_service.clear_babelio_suggestion(cache_id)`
   (`$unset babelio_url, babelio_publisher`). `mark_as_processed` ne fait que des `$set`.

## Réparation prod

`scripts/fix_issue_447_pesatori.py` (dry-run par défaut, `--apply`, idempotent, ids en
constantes) : recrée Marco Pesatori, lui rattache le livre, retire `url_babelio` et
`cover_mismatch_url_found`, `$pull` le livre de Donner, corrige `author_id` et l'URL du cache.
Appliqué en prod le 03/12/2026 avec l'accord de l'utilisateur, vérifié par relecture.

## Tests

- `tests/test_author_url_collision_merge.py` : cas Pesatori/Donner (page d'un autre livre → deux
  auteurs restent), y compris quand le livre a déjà une couverture. Le helper `_enrich()` des tests
  existants mocke maintenant aussi `fetch_cover_url_from_babelio_page`, sinon appel réseau réel
  (test passé de 0,07 s à 6 s : signe d'un mock manquant).
- `tests/test_validate_suggestion_babelio_url.py` : `clear_babelio_suggestion` appelé sans URL, pas
  avec ; `test_keeps_existing_cover` vérifie que la couverture existante n'est pas remplacée (la page
  est désormais lue pour le contrôle du titre).
- `tests/test_livres_auteurs_cache_clear_babelio.py` : `$unset` réel sur mongomock.
- `frontend/tests/integration/LivresAuteurs.babelioUrl.test.js` : champ vidé ⇒ ni URL ni éditeur.

## Leçons

- Une URL Babelio fausse ne reste pas locale : l'URL auteur lue sur sa page déclenche la fusion
  d'auteurs par URL. Tout chemin qui lit l'auteur depuis une page livre doit d'abord vérifier que
  la page affiche bien le livre attendu.
- `get_livre_with_episodes()` utilise un `$lookup` avec `let`, non supporté par mongomock : il
  renvoie `None` dans les tests mongomock.
- La base locale ne contenait pas l'épisode : diagnostic fait en lecture seule sur la prod
  (accord explicite de l'utilisateur).
