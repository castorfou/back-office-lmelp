# Construire et signer le relai du cookie Babelio

Le [relai du cookie Babelio](../user/relai-cookie-babelio.md) est une extension Firefox dont
le code est dans `tools/babelio-cookie-relay/`. Firefox n'installe durablement qu'une
extension signée par Mozilla. La signature se fait sur le canal « unlisted » : l'extension
n'est pas publiée sur addons.mozilla.org, Mozilla rend seulement un `.xpi` signé.

## Fichiers

| Fichier | Rôle |
|---|---|
| `manifest.json` | Nom, version, permissions, identifiant de l'extension |
| `relay.js` | Toute la logique ; reçoit `browser` et `fetch`, donc testable |
| `background.js` | Branche la logique sur les événements de Firefox |
| `options.html`, `options.js` | Page de réglage de l'adresse de lmelp |
| `build.sh` | Valide, construit et signe |

Le choix d'une extension est expliqué dans
l'[ADR 0004](../adr/0004-cookie-babelio-relaye-par-une-extension-firefox.md).

## Essayer sans signer

Dans Firefox : `about:debugging` → « Ce Firefox » → « Charger un module complémentaire
temporaire » → `tools/babelio-cookie-relay/manifest.json`. L'extension disparaît au
redémarrage de Firefox.

Les tests tournent avec Vitest :

```bash
cd /workspaces/back-office-lmelp/frontend && npx vitest --run tests/babelioCookieRelay.spec.js
```

## Obtenir les clés AMO

À faire une seule fois :

1. Connectez-vous sur [addons.mozilla.org](https://addons.mozilla.org/) avec un compte
   Mozilla (créez-le au besoin).
2. Ouvrez la page des [clés d'API](https://addons.mozilla.org/developers/addon/api/key/)
   et générez une paire.
3. Conservez l'émetteur (*JWT issuer*) et le secret (*JWT secret*) dans un gestionnaire de
   mots de passe.

Les clés permettent de signer des extensions en votre nom : elles ne se commitent jamais.

## Construire et signer

Depuis le devcontainer (le script a besoin de Node), à la racine du dépôt :

```bash
printf 'Émetteur AMO : '; read -r AMO_JWT_ISSUER
printf 'Secret AMO : '; read -rs AMO_JWT_SECRET; echo
export AMO_JWT_ISSUER AMO_JWT_SECRET
./tools/babelio-cookie-relay/build.sh
```

La saisie par `read` évite de laisser le secret dans l'historique du shell.

Le script valide l'extension, construit le paquet puis l'envoie à Mozilla et attend la
signature. Le `.xpi` signé arrive dans `tools/babelio-cookie-relay/dist/`, ignoré par git.
L'attente de l'approbation peut durer. Si le script s'arrête avant la fin, ne le relancez pas
avec la même version : récupérez le `.xpi` approuvé parmi
[vos modules](https://addons.mozilla.org/developers/addons).
Sans les deux variables, le script s'arrête au paquet non signé, que Firefox refuse
d'installer durablement.

## Installer le `.xpi`

1. Ouvrez `about:addons` (**Extensions et thèmes** dans le menu **☰**, ou `Ctrl+Shift+A`).
2. Roue dentée **⚙** → **Installer un module depuis un fichier…** (*Install Add-on From File…*)
3. Choisissez le `.xpi` signé et acceptez les permissions.
4. [Réglez l'adresse de lmelp](../user/relai-cookie-babelio.md#regler).

Glisser le `.xpi` dans une fenêtre Firefox l'installe aussi. Conservez une copie du fichier :
`dist/` n'est pas suivi par git.

## Publier une nouvelle version

Mozilla refuse de signer deux fois la même version :

1. Augmentez `version` dans `manifest.json` et commitez ce changement.
2. Relancez `build.sh` avec les clés.
3. Installez le nouveau `.xpi` par-dessus l'ancien : le réglage est conservé.
