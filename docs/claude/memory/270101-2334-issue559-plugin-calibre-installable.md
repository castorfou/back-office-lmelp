# Issue #559 — Plugin Calibre « lmelp » installable depuis lmelp

Troisième ticket de la spec « Plugin Calibre lmelp » (#556), après #557. Branche
`559-plugin-calibre-lmelp-installable-depuis-lmelp`. Installation confirmée par
l'utilisateur dans son Calibre Flatpak.

## Ce qui a été fait

- `tools/calibre-plugin/plugin/` : le plugin 0.1.0 (bouton « lmelp », menu « Réglages… »,
  adresse de lmelp). `regles/` est du Python pur, `adaptateur/` parle à Calibre et Qt.
- `src/back_office_lmelp/services/plugin_calibre_service.py` : ZIP assemblé à la demande,
  avec l'adresse de lmelp dans `lmelp.json`. `GET /api/applis/plugin-calibre` et
  `GET /api/applis/plugin-calibre/zip?adresse=` (`app.py`).
- `frontend/src/views/PluginCalibre.vue` (`/applis/plugin-calibre`) sur le gabarit
  `frontend/src/components/PageAppli.vue` (date et lien des versions facultatifs), et une
  deuxième carte dans `frontend/src/views/Dashboard.vue`.
- `docker/build/backend/Dockerfile` copie le plugin dans `/app/tools/`.
- `scripts/verifier_version_plugin.py` et job `version-plugin` de `ci-cd.yml` : plugin
  modifié sans version augmentée = PR en échec.
- Tests : `tests/test_api_plugin_calibre.py`, `tests/test_plugin_calibre_regles.py`,
  `tests/test_plugin_calibre_organisation.py`, `tests/test_verifier_version_plugin.py`,
  `frontend/src/views/__tests__/PluginCalibre.spec.js`.

## Apprentissages

- L'adresse doit venir du navigateur (`window.location.origin`) : derrière le nginx du
  frontend, le backend ne la connaît pas.
- La règle d'adresse existe deux fois (backend et plugin, sans code commun à
  l'exécution) : `tests/fixtures/adresses_lmelp.py` fait passer les mêmes cas aux deux.
- Le ZIP n'inscrit l'adresse qu'au premier démarrage ; ensuite le réglage l'emporte,
  sinon chaque mise à jour l'écraserait.
- Un job CI sauté ferait sauter les déploiements qui dépendent de `quality-gate` : le job
  `version-plugin` existe partout, seule son étape est réservée aux PR.
- `mypy_path` suffit pour vérifier `regles/` ; l'ajouter aussi à `files` donne « found twice ».
- Calibre propose lui-même les barres d'outils, mais seulement à la première installation
  par l'écran « Extensions ». `add_plugin()` appelé par un script ne le fait pas : un essai
  qui l'utilise ne montre pas le bouton.
- Le bouton arrive en dernier : il est caché derrière « ⋮ » dans une fenêtre étroite.
- Calibre se pilote sans écran (Xvfb) avec un petit plugin d'essai et
  `CALIBRE_CONFIG_DIRECTORY`. Partir d'une configuration complète : sans
  `dynamic.pickle.json`, l'essai reste bloqué. Garder une référence Python aux fenêtres
  Qt créées, sinon elles sont détruites aussitôt.
- Version 1.0.0 réservée à la fin de la version 1 du plugin (#562, #563).
