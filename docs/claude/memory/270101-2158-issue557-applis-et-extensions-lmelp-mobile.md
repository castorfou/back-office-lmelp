# Issue #557 — Zone « Applis et extensions » et page lmelp-mobile

Premier ticket de la spec « Plugin Calibre lmelp » (#556). Branche
`557-zone-applis-et-extensions-et-page-lmelp-mobile`.

## Ce qui a été fait

- `src/back_office_lmelp/services/applis_service.py` : dernière release `vX.Y.Z` de
  `castorfou/lmelp-mobile` avec un `.apk`, gardée une heure ; en panne, la dernière
  version connue sert encore. `GET /api/applis/lmelp-mobile` (`app.py`), `503` si rien
  n'est connu.
- `frontend/src/components/PageAppli.vue` : gabarit d'une page d'outil (rôle, version,
  bouton d'installation, étapes, slot), prévu aussi pour le relai (#558) et le plugin (#559).
- `frontend/src/views/AppliMobile.vue` (`/applis/lmelp-mobile`) : gabarit + configuration
  de la clé d'écoute, déplacée dans `frontend/src/components/ConfigurationMobile.vue`.
  `/configuration-mobile` redirige.
- `frontend/src/views/Dashboard.vue` : zone « Applis et extensions », une carte par page
  existante.
- Tests : `tests/test_api_applis.py` (vrai serveur local qui imite GitHub),
  `frontend/src/views/__tests__/AppliMobile.spec.js`.

## Apprentissages

- La release « Latest » de lmelp-mobile est celle des données (`data-vN`), pas l'appli :
  `releases/latest` donnerait le mauvais fichier. Comparer les versions comme des nombres
  (1.10 > 1.9), et lire plusieurs pages car les releases de données s'accumulent.
- GitHub limite les appels anonymes à 60 par heure et par IP : d'où l'appel par le backend
  avec mémoire, pas par le navigateur.
- Une page destinée au téléphone se mesure à 390 px (`scrollWidth` et `innerWidth`) : la
  configuration débordait, ce qu'aucun test jsdom ne voit.
- Le QR code ne s'affiche pas sur `localhost`. Pour le voir en dev, servir le frontend
  sous une adresse `lmelp.…` avec `page.route()` de Playwright.
- Ne jamais essayer « Invalider » sur des données réelles : tous les auditeurs seraient coupés.
