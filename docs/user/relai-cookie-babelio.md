# Relai du cookie Babelio

Le relai est une extension Firefox qui envoie à lmelp le cookie Babelio de votre navigateur,
à chaque changement, toutes les 10 minutes et au démarrage de Firefox. Il remplace la copie
à la main dans les outils de développement.

Il ne fonctionne que dans **Firefox**, depuis le **profil connecté à Babelio**. Il ne contacte
jamais Babelio : il lit les cookies déjà présents dans Firefox.

## Installer

Le code se trouve dans `tools/babelio-cookie-relay/`.

- **Installation permanente** : Firefox n'accepte durablement qu'une extension signée par
  Mozilla. [Construisez et signez le `.xpi`](../dev/relai-cookie-babelio.md), puis
  [installez-le](../dev/relai-cookie-babelio.md#installer-le-xpi) depuis `about:addons`.
  Après une nouvelle version, réinstallez le nouveau `.xpi`.
- **Essai temporaire** : `about:debugging` → « Ce Firefox » → « Charger un module
  complémentaire temporaire » → `manifest.json`. L'extension disparaît au redémarrage de
  Firefox.

## Régler

À l'installation, la page de réglage s'ouvre. Tant que l'adresse n'est pas réglée, un clic
sur l'icône la rouvre. Pour la modifier ensuite : `about:addons` → **Extensions** → menu `⋯`
du relai → **Préférences**.

1. Saisissez l'adresse de lmelp, celle que vous ouvrez dans le navigateur.
2. **Enregistrer**, puis acceptez l'autorisation demandée par Firefox.
3. **Tester** vérifie que lmelp répond.

Si l'icône n'apparaît pas dans la barre d'outils, épinglez-la depuis le menu des extensions.

## Utiliser

Rien à faire tant que Firefox reste connecté à Babelio. Dans lmelp, le panneau
**Cookie Babelio** affiche « 🦊 Relai Firefox actif », avec l'heure de réception ; le champ de
saisie reste disponible par « Remplacer à la main ».

Un clic sur l'icône du relai ouvre Babelio (ou recharge son onglet). **Après une longue
absence, cliquez dessus avant de valider** : la visite rafraîchit les cookies, et le relai les
envoie aussitôt.

## Badges

| Badge | Signification | Que faire |
|---|---|---|
| `OK` | Cookie relayé | Rien |
| `⛔` | lmelp a reçu le cookie, mais Babelio est bloqué (403, vérification humaine ou IP bannie) | Voir le panneau Cookie Babelio ou **Contrôle Babelio** |
| `KO` | Firefox n'est pas connecté à Babelio : rien n'est envoyé | Cliquez sur l'icône et connectez-vous |
| `?` | Adresse de lmelp non réglée ou non autorisée | Cliquez sur l'icône |
| `!!` | lmelp a refusé le cookie | Vérifiez l'adresse saisie et les journaux de lmelp |
| `X` | lmelp injoignable | Vérifiez que lmelp tourne et l'adresse saisie |
| `!` | Firefox ne livre pas les cookies | Vérifiez les permissions de l'extension |

## Limites

- Après une déconnexion de Babelio, le relai n'envoie plus rien ; le dernier cookie reste sur
  le serveur jusqu'à sa péremption.
- Firefox fermé plus de 30 minutes : le cookie du serveur est périmé jusqu'au redémarrage.
- Le relai ne sait pas si Babelio accepte encore la session. Un blocage ouvert par un 403 ou
  une vérification humaine n'est levé que par une nouvelle connexion à Babelio : le même
  cookie renvoyé ne suffit pas.
