# Issue #535 : validateur de schéma MongoDB sur `livres`

## Ce qui a été fait

- `MongoDBService.poser_validateur_livres()`
  (`src/back_office_lmelp/services/mongodb_service.py`) : `$jsonSchema` qui impose des
  chaînes dans `episodes` et `avis_critiques`. `collMod`, ou `create_collection` si
  `livres` n'existe pas (`collMod` échoue sur une collection absente).
- Appel au démarrage dans `lifespan` (`src/back_office_lmelp/app.py`) ; un échec est
  journalisé et ne bloque pas.
- `merge_duplicate_group()` (`services/duplicate_books_service.py`) convertit les listes
  en chaînes ; `Book.for_mongodb_insert()` (`models/book.py`) n'écrit plus `null`.
- Tests : `tests/test_validateur_livres.py`.

## Apprentissages

- `validationLevel: moderate` : un document déjà invalide n'est plus contrôlé du tout,
  même sur un nouvel `ObjectId`. `strict` bloquerait toute mise à jour de ces documents.
  Une base locale non réparée en contient.
- Un validateur rend bruyantes des écritures jusque-là tolérées : une union de listes
  recopiée d'un document invalide vers un document valide est refusée, et `null` à la
  place d'un tableau aussi.
- Ni `mongomock` ni les mocks n'appliquent les validateurs. Les tests utilisent un vrai
  MongoDB, base jetable, seulement si `MONGODB_URL` pointe sur `localhost` (jamais la
  prod) ; serveur injoignable : skip en local, échec en CI (service `mongo:7`).
- `mongorestore --drop` recrée la collection avec les métadonnées du dump : un dump sans
  validateur le fait disparaître, le démarrage suivant le repose.

## À surveiller

Le droit `collMod` en prod n'est pas vérifié : lire le log au premier déploiement
(« Validateur de schéma de livres non posé »).
