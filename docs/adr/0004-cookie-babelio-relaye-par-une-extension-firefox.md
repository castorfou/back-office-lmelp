---
status: accepted
---

# Le cookie Babelio est relayé par une extension Firefox, sans élargir le CORS ni lever un blocage

Coller le cookie Babelio à la main (F12, onglet Réseau, copier l'en-tête `Cookie`) devait se
refaire toutes les 30 minutes, durée de vie d'un cookie enregistré sur le serveur. Le cookie
arrive désormais par le **relai du cookie Babelio** : une extension Firefox
(`tools/babelio-cookie-relay/`) qui lit les cookies `babelio.com` dans le magasin du
navigateur et les envoie à `POST /api/babelio/cookie`, à chaque changement, toutes les
10 minutes et au démarrage de Firefox. Elle n'envoie rien tant que `id_user` et `bbac` sont
absents : une déconnexion par le menu Babelio efface ces deux cookies (`PHPSESSID`, lui,
reste avec la même valeur).

Le relai ne fonctionne que dans Firefox, et seulement depuis le profil connecté à Babelio.
Ce n'est pas une limite à lever plus tard : `id_user` et `bbac` sont HttpOnly, donc
invisibles pour `document.cookie`, et seule l'API `cookies` d'une extension les lit. lmelp
imite par ailleurs l'empreinte réseau de Firefox (`curl_cffi`) et rejoue le `User-Agent` de
la requête qui a enregistré le cookie : le relai ne doit donc jamais envoyer un `User-Agent`
à lui, il se signale par un champ `source: "relay"` dans le corps de la requête.

Un envoi automatique ne doit pas lever un blocage. Un cookie dont `PHPSESSID`, `id_user` et
`bbac` sont identiques à ceux du cookie stocké remet sa date à jour, mais ne ferme pas un
circuit ouvert sur `http_403` ou `captcha` : sans cette règle, le relai renverrait le même
cookie dans les 10 minutes qui suivent un 403, la requête suivante prendrait un second 403,
et Babelio bannirait l'adresse IP pendant environ 24 h. Les autres cookies (mesure
d'audience, `g_state`) changent à chaque page vue et ne comptent pas dans la comparaison.

## Considered Options

- **Userscript (Greasemonkey) ou bookmarklet** : écartés, ils ne voient pas les cookies
  HttpOnly, qui sont justement ceux de la connexion.
- **Autoriser l'origine `moz-extension://…` dans le CORS de production** : écarté, la regex
  aurait ouvert toute l'API, avec identifiants, à n'importe quelle extension installée. Une
  extension qui déclare l'URL de lmelp dans ses permissions d'hôte n'est pas soumise au
  preflight ; la configuration CORS ne change pas.
- **N'envoyer qu'aux changements de cookies** : écarté, le cookie expirerait 30 minutes après
  la dernière visite sur Babelio et la boucle manuelle reviendrait sous une autre forme.
- **Vérifier la session depuis Firefox avant chaque envoi** (une requête vers babelio.com) :
  pas retenu pour l'instant. Rien n'indique encore que `id_user` et `bbac` ne suffisent pas à
  Babelio pour reconnaître une session après une longue absence ; cette option revient si un
  cookie relayé déclenche un 403.

## Consequences

- Le serveur ne sait pas si la session Babelio est encore vivante : un cookie relayé reste
  un indice, pas une preuve. Après une longue absence, un clic sur l'icône du relai avant de
  valider lève le doute : il ouvre Babelio (ou active son onglet), ce qui rafraîchit les
  cookies, et le relai envoie aussitôt le nouveau cookie.
- Firefox Release n'installe de façon permanente qu'une extension signée par Mozilla : le
  relai est signé en *unlisted* sur addons.mozilla.org à chaque nouvelle version.
- Les pages qui interrogent Babelio relisent l'état du cookie sur le serveur quand leur compte
  à rebours local atteint zéro, sinon elles ignoreraient les envois du relai.
