# Transcription automatisée via PGX

back-office-lmelp transcrit les épisodes audio en s'appuyant sur une station GPU dédiée
(surnommée **PGX**), que le NAS joint en SSH — sur le réseau local ou à distance via le VPN
du NAS (voir [PGX hors du réseau local](#pgx-hors-du-reseau-local)). Un service de transcription tourne en permanence
sur cette station : il surveille un répertoire, transcrit automatiquement tout fichier
audio qui y est déposé, et écrit le résultat dans un répertoire de sortie.

La page dédiée **Transcription PGX** (`/transcription-pgx`) affiche l'état de PGX et
permet de déclencher la transcription de tous les épisodes en attente en une seule
action. Elle est accessible depuis la section **"Podcast Masque Et La Plume"** du
tableau de bord, aux côtés de la tuile "Monitoring Downloads" (synchronisation RSS) —
deux fonctionnalités liées mais indépendantes, chacune avec sa propre page.

## Ce que fait une transcription

Pour chaque épisode sans transcription, dans l'ordre :

1. Si une transcription a déjà été produite lors d'un run précédent et se trouve encore
   sur le disque local (à côté du fichier audio), elle est réutilisée directement — aucun
   nouvel envoi vers PGX n'est nécessaire pour cet épisode.
2. Sinon : vérification que PGX est joignable sur le réseau, envoi du fichier audio par
   `scp`, attente de la transcription générée par le service PGX, puis rapatriement du
   fichier de transcription.
3. Intégration du texte en base MongoDB.

Le bouton **"▶️ Lancer la transcription des épisodes en attente"** est **désactivé** tant
que la checklist de diagnostic n'est pas entièrement verte (machine joignable,
authentification SSH, répertoires distants) ou qu'aucun épisode n'est en attente — un
message invite alors à corriger la configuration avant de réessayer, plutôt que de laisser
échouer une transcription vouée à l'échec.

Le traitement porte sur **tous** les épisodes en attente en une seule fois, traités les uns
après les autres (une seule machine PGX, pas de traitement en parallèle). Un épisode qui
arrive pendant un cycle (nouvel épisode RSS, émission ajoutée) rejoint ce cycle : le journal
affiche « 1 épisode(s) ajouté(s) au cycle en cours » et il est traité après les autres. Un
épisode en échec n'est pas retenté dans le même cycle. La progression
s'affiche en temps réel : épisode en cours, logs détaillés par étape, résultat final
(succès/échec par épisode).

Pendant un cycle, le bouton « ▶️ Lancer la transcription » est grisé et un message le
rappelle : les épisodes en attente, dont la liste est alors intitulée « en cours de
traitement », seront traités à la suite sans rien relancer.

!!! info "Un échec sur un épisode n'arrête pas les autres"
    Si un épisode échoue (timeout, erreur de transfert), le traitement passe au suivant de
    la file plutôt que d'abandonner l'ensemble — sauf si PGX elle-même est injoignable dès
    le départ, auquel cas toute la file s'arrête immédiatement (un nouvel essai réseau par
    épisode ne résoudrait rien).

!!! info "Pas de réveil automatique"
    PGX doit être **allumée manuellement** avant de lancer une transcription. Le pipeline ne
    tente aucun réveil à distance (Wake-on-LAN) : sur une machine Wi-Fi uniquement avec la
    mise en veille système désactivée pour des raisons de stabilité GPU, ce mécanisme n'est
    pas fiable. Depuis un déclenchement manuel (bouton), le pipeline s'arrête immédiatement
    avec un message clair invitant à l'allumer puis à réessayer — depuis un déclenchement
    externe automatisé, voir "Déclenchement automatique et historique" ci-dessous.

## Accès à l'interface

### Depuis le tableau de bord

Deux tuiles y mènent :

- **"Épisodes sans transcription"** de la section "Informations générales".
- **"Transcriptions PGX"** de la section "Podcast Masque Et La Plume".

### Navigation directe

URL directe : `/transcription-pgx`

## Vérifier la configuration

La checklist de diagnostic s'exécute **automatiquement** au chargement de la page, avec un
statut 🟢/🔴/⚪ par étape, et reste **toujours visible** — y compris quand la configuration
PGX est incomplète :

1. **PGX localisée** — lmelp cherche la machine qui présente la clé d'hôte de PGX
   (`PGX_HOST_KEY`), sans authentification : d'abord à la dernière adresse où il l'a
   trouvée, puis à `PGX_HOST`, puis dans les plages de `PGX_HOST_CANDIDATES`. PGX est
   reconnue à cette clé, jamais à son adresse. Le détail donne l'adresse trouvée et signale
   l'écart éventuel : « PGX trouvée en 192.168.49.10 (PGX_HOST vaut 192.168.49.6) ».
2. **Authentification SSH (clé dédiée)** — une vraie connexion est testée (pas juste le
   port ouvert). En cas d'échec, le détail SSH réel est inclus dans le message pour en
   identifier la cause précise (voir [Dépannage](#depannage)).
3. **Répertoire audio distant** — le répertoire configuré existe sur PGX.
4. **Répertoire transcriptions distant** — le répertoire configuré existe sur PGX.

Chaque étape court-circuite les suivantes si elle échoue (inutile de tester
l'authentification si injoignable, par exemple). Si des variables d'environnement PGX sont
manquantes (voir `docs/dev/environment-variables.md`), aucun appel réseau n'est tenté : les 5
étapes s'affichent en statut ⚪ (non exécuté) et un message au-dessus liste les variables
absentes.

Le bouton **"🔄 Rafraîchir le statut"** relance manuellement la checklist, la clé SSH et la
liste des épisodes en attente, sans recharger toute la page (utile après avoir allumé PGX ou
déployé une clé SSH sur `authorized_keys`).

## Clé SSH dédiée

Dès que `PGX_SSH_KEY_PATH` est configuré (voir `docs/dev/environment-variables.md`), la page
affiche :

- La **clé publique** générée automatiquement au premier démarrage (idempotent : la même
  clé est réutilisée à chaque redémarrage tant que le fichier existe à cet emplacement — sur
  un volume Docker persistant en production, elle ne change donc jamais après le premier
  déploiement).
- La **commande à exécuter sur PGX** pour l'autoriser :
  ```bash
  echo '<clé publique>' >> ~/.ssh/authorized_keys
  ```

Cette section reste visible même si le reste de la configuration (`PGX_HOST`, `PGX_USER`,
répertoires distants) est encore incomplet — la clé doit pouvoir être déployée sur PGX en
amont, avant que les autres variables ne soient renseignées.

## PGX hors du réseau local {#pgx-hors-du-reseau-local}

C'est toujours le backend (sur le NAS) qui ouvre la connexion SSH vers PGX : PGX peut donc
se trouver n'importe où, du moment que le NAS la joint. Quand PGX n'est pas sur le réseau
local du NAS, elle se connecte en **cliente du serveur VPN OpenVPN du NAS** ; le NAS — y
compris le conteneur backend — joint alors PGX par son IP VPN.

Pas à pas complet (vérifications, pare-feu, retour sur le réseau local) :
[`docs/runbooks/pgx-vpn-client.md`](https://github.com/castorfou/back-office-lmelp/blob/main/docs/runbooks/pgx-vpn-client.md)
dans le dépôt.

Configuration côté PGX :

1. Placer le profil `.ovpn` exporté depuis Synology VPN Server dans
   `/etc/openvpn/client/nas.conf`, en y ajoutant :
   ```
   pull-filter ignore redirect-gateway
   auth-user-pass /etc/openvpn/client/nas.auth
   ```
   - `pull-filter ignore redirect-gateway` (split tunnel) : seul le trafic vers les réseaux
     du NAS passe par le VPN ; le reste du trafic de PGX (mises à jour, images Docker,
     modèles) sort directement par sa connexion locale.
   - `nas.auth` contient l'identifiant VPN sur la première ligne et le mot de passe sur la
     seconde (`chmod 600`) : indispensable pour une connexion sans saisie.
2. `sudo systemctl enable --now openvpn-client@nas` : PGX rejoint le VPN à chaque démarrage
   et se reconnecte après une coupure.
3. Renseigner `PGX_HOST_CANDIDATES` avec le pool du VPN et le réseau local
   (`192.168.49.0/24,192.168.50.0/24` sur le NAS), puis redémarrer le conteneur backend.
   `PGX_HOST` peut garder n'importe laquelle des deux adresses habituelles de PGX.

!!! warning "L'IP VPN n'est pas réservée"
    Synology VPN Server attribue les IP OpenVPN dynamiquement : celle de PGX peut changer
    d'une connexion à l'autre, et une autre machine cliente du VPN peut récupérer l'ancienne.
    Avec `PGX_HOST_CANDIDATES`, lmelp retrouve PGX tout seul, sur le VPN comme au retour à
    la maison d'été, sans modification de `PGX_HOST`. Une machine qui occupe l'ancienne
    adresse de PGX est ignorée, puisqu'elle ne présente pas la clé `PGX_HOST_KEY`.

## PGX perd le réseau pendant une transcription

Si PGX devient injoignable au milieu d'une transcription (réseau perdu, mise en veille),
l'épisode en cours n'est pas compté en échec : la transcription **se met en pause**.

- Une notification « PGX injoignable — transcription en attente » prévient tout de suite.
- Le panneau de progression affiche ⏳ et l'heure de la prochaine tentative ; le backend
  réessaie toutes les heures pendant 24 h au plus.
- Une fois PGX de retour sur le réseau, **🔁 Réessayer maintenant** reprend sans attendre,
  au même épisode.
- Au-delà de 24 h, la transcription est abandonnée ; les épisodes restants repartent au
  prochain lancement.

## Déclenchement automatique et historique

En plus du bouton manuel, la transcription peut être déclenchée par un outil
d'automatisation externe (n8n/Automatisch), par exemple une fois par jour ou à la
détection d'un nouvel épisode via le flux RSS déjà en place. Ce déclenchement
externe se distingue du bouton par un comportement plus tolérant à une PGX éteinte :

!!! tip "Retry automatique si PGX est éteinte"
    Si PGX est injoignable au moment d'un déclenchement externe, le backend ne
    reste **pas bloqué en échec** : il réessaie automatiquement, toutes les heures,
    pendant 24h maximum — sans qu'il soit nécessaire de redéclencher manuellement.
    Une notification (si les notifications ntfy.sh sont configurées) prévient dès
    le premier échec, pour savoir qu'il faut allumer PGX — pas de rappel répété
    ensuite tant que PGX reste éteinte. Chaque épisode transcrit avec succès (ou en
    échec) envoie ensuite sa propre notification, avec son titre, comme pour les
    nouveaux épisodes détectés sur le flux RSS.

Une nouvelle section **"📋 Historique des transcriptions"**, sous le panneau de
progression, liste tous les cycles — qu'ils aient été déclenchés manuellement
(bouton) ou automatiquement — avec leur date (heure de fin, ou heure de début tant
que le cycle n'est pas terminé), leur mode de déclenchement, leur statut
(`success`/`error`/`pgx`), et le nombre d'épisodes traités. Cliquer sur une ligne
déroule le détail : épisodes traités (succès/échec) et, le cas échéant, l'heure de
démarrage, un résumé des tentatives de retry ("repris après N tentative(s)" ou
"toujours injoignable"), et le détail de chaque tentative.

Un cycle qui attend PGX (statut `pgx`) apparaît **dès sa première tentative
ratée** — pas seulement une fois terminé — pour rester visible même si l'attente
dure plusieurs heures. La liste et le détail ouvert se rafraîchissent
automatiquement pendant qu'un cycle est en cours, et au clic sur "🔄 Rafraîchir".

Si un cycle est en attente d'une prochaine tentative de retry, un bandeau
⏳ apparaît dans le panneau de progression, indiquant l'heure approximative de la
prochaine tentative.

!!! tip "Réessayer sans attendre la prochaine tentative"
    Pendant cette attente, le bouton devient **"🔁 Réessayer maintenant"**. Une fois PGX
    allumée, cliquez sur "🔄 Rafraîchir le statut" : quand la checklist est entièrement
    verte, le bouton est actif et relance tout de suite la recherche de PGX. Le cycle
    reprend alors là où il s'était arrêté. Si PGX reste introuvable, l'attente horaire
    reprend, avec la même limite de 24h.

## Retranscription horodatée de l'archive

Les Passages audio (écouter ce que les critiques disent d'un livre) s'appuient sur la
transcription **horodatée** de chaque épisode, ses Segments. Les épisodes transcrits avant
la sortie horodatée n'en ont pas.

La section **🕒 Retranscription horodatée de l'archive** donne le nombre d'épisodes qui ont un
audio mais pas encore de Segments, et la durée estimée sur PGX (environ 4 à 5 min par
épisode). Le bouton **▶️ Retranscrire l'archive**, après confirmation, les met tous en file :

- chaque épisode repasse par PGX ; sa transcription texte est **remplacée** par celle de la
  même passe, et ses Segments sont enregistrés (les Passages sont alors repérés) ;
- les résumés déjà générés ne sont pas touchés ;
- pas de notification par épisode : une seule, à la fin, avec le nombre de réussites et
  d'échecs (ou, si la passe s'est arrêtée, le nombre d'épisodes non traités et pourquoi) ;
- un nouvel épisode arrivé pendant la passe est transcrit juste après l'épisode en cours,
  avec sa notification habituelle ;
- la progression se suit dans le même panneau que la transcription des nouveaux épisodes,
  et le cycle apparaît « archive » dans l'historique.

Le bouton est désactivé pendant un autre cycle, et disparaît quand tous les épisodes ont
leurs Segments. Si PGX perd le réseau en cours de route, la retranscription se met en pause
(voir ci-dessous) ; si elle est abandonnée, les épisodes restants sont repris au prochain
clic.

## Dépannage {#depannage}

### "PGX injoignable"

- Vérifiez que PGX est bien sous tension et sur le réseau — aucun réveil automatique n'est
  tenté, elle doit être allumée manuellement au préalable.
- PGX hors du réseau local : vérifiez qu'elle est connectée au VPN du NAS et que son IP
  `tun0` est dans une plage de `PGX_HOST_CANDIDATES` (voir
  [PGX hors du réseau local](#pgx-hors-du-reseau-local)).
- Consultez la checklist de diagnostic sur `/transcription-pgx` pour un état rapide.

### "PGX localisée" en 🔴

- « Aucune machine avec l'identité de PGX parmi les candidats (N hôte(s) répondent sur le
  port 22) » : PGX n'est sur aucune adresse de `PGX_HOST` ni de `PGX_HOST_CANDIDATES`.
  Vérifiez qu'elle est allumée et connectée, et que son IP (`ip -4 addr`) est dans une des
  plages. Les N machines qui répondent ont une autre clé d'hôte : lmelp ne leur parle pas.
- « PGX introuvable : recherche arrêtée après 30 s » : la recherche a atteint sa borne.
  Réduisez les plages de `PGX_HOST_CANDIDATES` aux réseaux où PGX peut réellement se
  trouver.
- « `<ip>` ne répond pas sur le port 22 » (sans `PGX_HOST_CANDIDATES`) : PGX n'est pas à
  l'adresse `PGX_HOST`.

Sans `PGX_HOST_CANDIDATES`, seule `PGX_HOST` est essayée et le message nomme ce qui s'y
trouve : « La machine sur `<ip>` n'est pas PGX (clé d'hôte différente) — l'adresse VPN a
probablement changé de machine », suivi de l'empreinte attendue (celle de `PGX_HOST_KEY`)
et de l'empreinte reçue.

- Une autre machine (le laptop, par exemple) occupe l'adresse `PGX_HOST`. lmelp refuse de
  lui parler : aucun audio ne lui est envoyé. Renseignez `PGX_HOST_CANDIDATES` pour que
  PGX soit retrouvée ailleurs.
- Si l'empreinte reçue est bien celle de PGX (`ssh-keygen -lf
  /etc/ssh/ssh_host_ed25519_key.pub` sur PGX), c'est `PGX_HOST_KEY` qui est fausse ou
  périmée (PGX réinstallée, `sshd` reconfiguré) : la recopier depuis PGX.
- « n'a présenté aucune clé d'hôte » : `sshd` ne répond pas sur cette adresse, ou ne
  propose pas de clé ED25519.

### "Authentification SSH (clé dédiée)" échoue malgré une clé bien déployée

Cette étape ne s'exécute que si PGX a été localisée, à l'adresse trouvée. Le message inclut le
**détail SSH réel** (stderr de la tentative de connexion) :

- `Permission denied (publickey,…)` : PGX refuse la clé dédiée. C'est le seul cas où le
  message renvoie vers `authorized_keys` : vérifiez que la clé publique y figure bien.
- `Permissions ... are too open` / `UNPROTECTED PRIVATE KEY FILE!` : la clé privée pointée
  par `PGX_SSH_KEY_PATH` a des permissions trop ouvertes (ex: `777` au lieu de `600`) — ssh
  l'ignore alors silencieusement et retombe sur une authentification par mot de passe, qui
  échoue.
- `Host key verification failed` : la machine a changé entre la vérification d'identité et
  la connexion (adresse VPN reprise entre-temps). Rafraîchir le statut.
- Un stderr vide malgré l'échec : ssh n'a donné aucun détail ; relancer la checklist.

### Échec de l'envoi ou du rapatriement du fichier (`scp`)

- Vérifiez que la clé privée SSH configurée est valide et lisible par le processus backend.
- Vérifiez que la clé publique correspondante est bien dans le `authorized_keys` du compte
  configuré sur PGX.
- Vérifiez que les répertoires distants audio/transcriptions existent bien sur PGX et sont
  accessibles en écriture/lecture par l'utilisateur SSH configuré.

### Timeout en attente de la transcription

- Vérifiez que le service de transcription tourne bien sur PGX et surveille effectivement
  le répertoire audio configuré.
- Pour un épisode particulièrement long, augmentez `PGX_TRANSCRIPTION_TIMEOUT_S` (voir
  `docs/dev/environment-variables.md`).
- Le service de transcription peut échouer sans le signaler, par exemple faute de mémoire
  GPU disponible : aucun fichier de transcription n'apparaît et l'attente va jusqu'au
  délai maximal. Consultez sur PGX le log de l'épisode, dans le répertoire `logs` du
  service, et libérez le GPU si besoin.
- Relancez ensuite la transcription depuis la page : si le fichier converti est resté sur
  PGX, le journal affiche `mp3 déjà sur PGX sans transcription, relance…` et la
  transcription repart sans nouvel envoi. L'utilisateur SSH doit pouvoir exécuter `docker`
  sur PGX.

### Reprendre une transcription déjà calculée

Si un cycle s'est interrompu après la transcription (PGX déconnectée du réseau, backend
redémarré…), le fichier de transcription reste sur PGX. Relancez simplement la
transcription depuis la page : le journal affiche `transcription déjà présente sur PGX,
rapatriement…` et la transcription est récupérée en quelques secondes, sans renvoyer
l'audio ni relancer le calcul.

Une commande vers PGX qui ne répond plus ne bloque pas la page : chaque commande ssh/scp
courte est limitée à 60 secondes et une connexion perdue est coupée au bout d'environ
45 secondes. L'épisode concerné passe en échec, les suivants sont traités, et le bouton
**"▶️ Lancer"** redevient actif à la fin du cycle.

### Erreur `[Errno 2] No such file or directory` dans les logs backend

Toutes les étapes de diagnostic échouent avec cette erreur (et non un message d'échec
d'authentification ou de joignabilité). Cela signifie que les commandes système `ssh`/`scp`
ne sont pas installées dans l'environnement d'exécution du backend — pas un problème de
configuration PGX. En déploiement Docker, vérifiez que l'image du service `backend` inclut
bien le paquet `openssh-client` (voir `docs/dev/environment-variables.md` et la
documentation `docker-lmelp` du service `backend`).

## Voir aussi

- `docs/dev/environment-variables.md` — configuration complète des variables `PGX_*`.
- `docs/dev/pgx-transcription.md` — documentation développeur (architecture, patterns).
- `docs/dev/automatisch-pgx-transcription.md` — configuration du déclenchement externe
  via Automatisch, sur le modèle de la synchronisation RSS.
