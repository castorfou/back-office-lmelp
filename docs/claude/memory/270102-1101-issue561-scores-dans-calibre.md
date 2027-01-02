# Issue #561 — Scores lmelp et liens Babelio reçus dans Calibre

Cinquième ticket de la spec « Plugin Calibre lmelp » (#556), après #560. Branche
`561-scores-lmelp-et-liens-babelio-reçus-dans-calibre`. Plugin en version 0.2.0.

## Ce qui a été fait

- `GET /api/applis/plugin-calibre/livres` (`livres_plugin_calibre_service.py`) : livres de la
  bibliothèque virtuelle associés, avec lien Babelio et score éventuel.
- `DonneesIndisponiblesError` (`utils/pannes.py`) : levée par
  `CalibreMatchingService.associations()` et `RecommendationService.calculer_scores()`, rendue
  en 503. `match_all()` et `get_recommendations()` gardent leur liste vide.
- Plugin : `regles/donnees.py` (lire la réponse, nommer la panne, ligne du menu),
  `adaptateur/donnees.py` (appel dans un `ThreadedJob`, données gardées), menu « Actualiser ».
- Essais dans un vrai Calibre contre un faux lmelp local (`essais/faux_lmelp.py`).

## Apprentissages

- Huit pannes testées sur neuf passaient pour une réponse normale avec les services existants ; le
  résultat vide restait en cache 5 minutes. `associations()` relit donc tout, sans cache.
- `gui.quit()` juste après la fin d'une tâche bloque l'essai : Calibre garde la tâche « en
  cours » environ une seconde et demande s'il faut quitter. Le pilote attend `has_jobs()`.
- `ThreadedJob` ne rappelle pas si l'utilisateur arrête la tâche : `killable=False`, sinon
  « Actualisation en cours… » resterait affiché.
- `status_bar.show_message()` envoie aussi une notification du bureau.
- « Erreur de lmelp » (HTTP) et « lmelp injoignable » (réseau, 502, 504) sont distincts : cela
  a prouvé HTTPS depuis le Flatpak avant que la production ait l'endpoint (404).
- Changer l'adresse dans les réglages passe par `save_settings()` du plugin de base, appelé
  aussi depuis Préférences : c'est là qu'il faut prévenir le bouton (`actual_plugin_`).
