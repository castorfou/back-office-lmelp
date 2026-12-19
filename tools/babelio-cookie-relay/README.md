# Relai du cookie Babelio

Extension Firefox qui envoie à lmelp le cookie Babelio du profil connecté. Installation,
réglage, badges et dépannage : `docs/user/relai-cookie-babelio.md`. Pourquoi une extension,
et ce qu'elle ne fait pas : `docs/adr/0004-cookie-babelio-relaye-par-une-extension-firefox.md`.

## Fichiers

| Fichier | Rôle |
|---|---|
| `relay.js` | Toute la logique ; reçoit `browser` et `fetch`, donc testable |
| `background.js` | Branche la logique sur les événements de Firefox |
| `options.html`, `options.js` | Page de réglage de l'adresse de lmelp |

## Développer

```bash
cd frontend && npx vitest --run tests/babelioCookieRelay.spec.js
```

Pour essayer dans Firefox : `about:debugging` → « Ce Firefox » → « Charger un module
complémentaire temporaire » → `manifest.json`.

## Construire et signer

```bash
export AMO_JWT_ISSUER=...   # https://addons.mozilla.org/developers/addon/api/key/
export AMO_JWT_SECRET=...
./tools/babelio-cookie-relay/build.sh
```

Le `.xpi` signé arrive dans `dist/` (ignoré par git). Sans les deux variables, le script
valide et construit un paquet non signé. Mozilla refuse de signer deux fois la même
version : incrémenter `version` dans `manifest.json` avant chaque signature. Les clés ne se
commitent jamais.
