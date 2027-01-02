# Issue #560 — Essai automatique du plugin dans un vrai Calibre

Quatrième ticket de la spec « Plugin Calibre lmelp » (#556), après #559. Branche
`560-essai-automatique-du-plugin-dans-un-vrai-calibre`.

## Ce qui a été fait

- `.github/workflows/essai-calibre.yml` : Calibre 9.22.0 (empreinte vérifiée, archive en
  cache) sur `ubuntu-26.04`, seulement si le plugin ou `plugin_calibre_service.py` change.
- `tools/calibre-plugin/essais/` : `banc.py` (prépare, lance, juge), `preparation.py`
  (réglages et livres inventés, exécuté par Calibre), `pilote/` (plugin qui joue un
  scénario puis ferme Calibre), `scenarios/`, `test_demarrage.py`, `test_banc.py`.
- `tests/test_essai_calibre_workflow.py` : déclencheurs, versions fixes, délai, cache.

## Apprentissages

- Un plugin qui plante ne fait pas échouer Calibre : code 0, action toujours présente. Seule
  la trace Python dans la sortie le dit. `test_banc.py` casse le plugin exprès pour le garder vrai.
- Le verrou « un seul Calibre » est un socket abstrait nommé d'après l'uid
  (`calibre-singleinstance-<uid>-GUI`) : un autre HOME ou un autre USER ne l'évite pas. Le
  canal qui transmet un lancement au Calibre ouvert dépend, lui, de `USER` : le changer met la
  vraie bibliothèque à l'abri. Trouvé en lançant trois essais en parallèle.
- Dans une configuration neuve, couper l'assistant de bienvenue (`dynamic`,
  `welcome_wizard_was_run`) et le guide ajouté à la bibliothèque (`gprefs`,
  `quick_start_guide_added`).
- `xvfb-run` a besoin de `xauth`, que `--no-install-recommends` laisse de côté.
- Un filtre `paths` sur `pull_request` regarde toute la PR ; sur `push`, seulement le
  dernier envoi. Un cache créé par une PR ne sert qu'à elle : d'où le passage sur `main`.
- `workflow_dispatch` n'est utilisable qu'une fois le workflow sur `main`.
