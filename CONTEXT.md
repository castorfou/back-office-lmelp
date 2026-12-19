# lmelp

Application de consultation et d'administration des données du Masque et la Plume
(émissions, livres, critiques, avis), croisées avec la bibliothèque Calibre personnelle.

## Language

### Bibliothèque Calibre

**Bibliothèque source**:
La bibliothèque Calibre de référence, sur le PC où Calibre est utilisé : c'est là que toute
modification (lecture, note, tags) est d'abord enregistrée.
_Avoid_: base locale, Calibre local

**Copie Drive**:
La copie de la bibliothèque source tenue à jour sur le NAS par Synology Drive, dans le
dossier de sauvegarde du laptop.
_Avoid_: base NAS, backup Calibre

**Bibliothèque CWA**:
La copie de la bibliothèque appartenant à Calibre-Web-Automated, qui peut y écrire et
dont dépend la synchronisation de lecture KOReader.
_Avoid_: base NAS, books

**Copie servie**:
La copie Calibre que lmelp lit pour afficher les données Calibre, quelle qu'elle soit
(aujourd'hui la bibliothèque CWA).
_Avoid_: base NAS, réplique, base serveur

**Synchronisation Drive**:
Le transport continu de la bibliothèque source vers la copie Drive.
_Avoid_: synchro Calibre, synchro PC → NAS

**Synchronisation nocturne**:
La recopie quotidienne de la copie Drive vers la bibliothèque CWA, CWA étant arrêté pendant
la copie.
_Avoid_: rsync, nightly sync, synchro Calibre

**Synchronisation liseuse → Calibre**:
Le report dans la bibliothèque source de l'état tenu par la liseuse (progression, statut lu).
_Avoid_: synchro KOReader, synchro Calibre

**Fraîcheur Calibre**:
L'âge de la copie servie, c'est-à-dire le temps écoulé depuis sa dernière mise à jour.
_Avoid_: dernière synchro, date de synchro

**Délai de mise à disposition**:
Le temps entre l'enregistrement d'une modification dans la bibliothèque source et son
affichage dans lmelp.
_Avoid_: latence, retard de synchro

**Bibliothèque virtuelle**:
Les livres de la bibliothèque Calibre qui portent le tag de l'utilisateur (`guillaume`) :
lmelp ne voit et ne compare que ceux-là.
_Avoid_: bibliothèque personnelle, filtre Calibre

**Tag lmelp**:
Un tag Calibre préfixé `lmelp_`, qui dit d'où vient un livre au Masque : la date d'une
émission qui l'a discuté, ou le nom d'un critique qui en a fait un coup de cœur. lmelp sait
quels tags lmelp un livre doit porter ; tous les autres tags appartiennent à l'utilisateur.
_Avoid_: tag Masque, tag émission

**Association Calibre**:
Le lien que lmelp établit entre un livre de la base et un livre de la bibliothèque
virtuelle, en comparant titres et auteurs ; il peut se tromper (deux tomes d'une même
série).
_Avoid_: match, correspondance, liaison

**Association refusée**:
Une association Calibre que l'utilisateur a déclarée fausse (« ce livre Calibre n'est pas
ce livre-là ») : lmelp ne la propose plus, et ses écarts disparaissent avec elle ; elle
reste réversible.
_Avoid_: association ignorée, dissociation

**Écart Calibre**:
Une différence entre ce que lmelp attend d'un livre (auteur, titre, tags lmelp manquants
ou en trop) et ce que la copie servie contient pour le livre Calibre qui lui est associé ;
un écart porte sur un seul élément (un tag, le titre ou l'auteur). lmelp le signale, seul
le geste dans la bibliothèque source le résout.
_Avoid_: correction (réservé aux Passages), anomalie, incohérence

**Incohérence Calibre**:
Une contradiction interne à la bibliothèque virtuelle, sans rapport avec le Masque : un
livre lu sans le tag `lu`, un tag `lu` sans le tag `babelio`, un tag `lu` avec encore le
tag `onkindle`. Une incohérence porte sur un livre et une règle.
_Avoid_: écart (réservé à la comparaison avec lmelp), erreur de tags

**Écart ignoré**:
Un écart ou une incohérence que l'utilisateur a choisi de ne plus voir, pour une
association pourtant juste ; seul ce contenu exact est ignoré, un écart différent sur le
même livre réapparaît ; il reste réversible.
_Avoid_: correction ignorée, écart résolu

### Émissions du Masque et la Plume

**Épisode**:
Un enregistrement du Masque et la Plume consacré aux livres, entré dans la base avec son
audio (par le flux RSS, par un ajout depuis sa page radiofrance.fr ou par l'intégration
d'une remise), en attente ou non de transcription.
_Avoid_: émission (tant que les avis critiques ne sont pas générés)

**Remise**:
Un enregistrement que lmelp-pap met à la disposition de lmelp : il en copie l'audio dans le
dossier audio de lmelp et en écrit la fiche. pap décrit l'émission (titre, date de première
diffusion, durée, description, empreinte de l'audio) ; lmelp décide de l'épisode qu'elle
devient. pap garantit qu'une remise n'est pas une émission déjà présente dans lmelp :
lmelp ne recherche pas les doublons à l'intégration. Une remise ne se retire pas.
Dans l'interface, une remise s'affiche comme une « émission ancienne » : le mot remise
reste au code, à l'API et aux échanges avec pap.
_Avoid_: émission pap, fiche pap (comme synonyme), import

**Remise livrée**:
Une remise dont le fichier audio est présent dans le dossier audio de lmelp ; une remise
dont le fichier manque n'est pas livrée et ne peut pas être intégrée.
_Avoid_: remise reçue, remise disponible

**Intégration**:
Le geste explicite, remise par remise, qui fait d'une remise livrée un épisode de lmelp.
_Avoid_: import, synchronisation pap

**Émission**:
Un épisode dont les avis critiques ont été générés : il apparaît alors dans la page
Émissions, avec ses livres et ses critiques.
_Avoid_: épisode (une fois structuré)

**PGX**:
La station GPU personnelle qui transcrit les épisodes ; elle se déplace entre la maison
d'été et les quartiers d'hiver, et lmelp doit la joindre où qu'elle soit.
_Avoid_: serveur de transcription, machine locale

**Identité de PGX**:
La clé d'hôte SSH de PGX : c'est elle, et elle seule, qui permet de reconnaître PGX ; une
machine qui présente une autre clé n'est pas PGX, quelle que soit son adresse.
_Avoid_: IP de PGX, PGX_HOST

**Adresse de PGX**:
L'adresse IP où PGX est joignable à un moment donné (réseau de la maison d'été ou VPN du
NAS) ; elle change avec les déplacements et les connexions VPN, et ne prouve jamais
l'identité de PGX.
_Avoid_: hôte PGX, IP PGX (comme synonyme d'identité)

**Séquence**:
Un extrait de quelques minutes d'une émission, consacré à un seul livre, publié séparément
sur radiofrance.fr ; ce n'est jamais un épisode.
_Avoid_: clip, extrait audio

**Passage**:
La portion de l'audio d'une émission, repérée par lmelp, où les critiques parlent d'un
livre, débat compris ; un livre a un passage par citation dans chaque émission qui le discute. Contrairement à
la séquence, il est tiré de l'audio de lmelp, pas publié par radiofrance.fr.
Quand les critiques présentent deux livres d'un seul tenant, un même Passage vaut pour les
deux (**Passage partagé**) : une seule paire de bornes, corrigée une fois ; pour tous les
lecteurs (fiches, API mobile), chaque livre a un Passage ordinaire.
Un livre cité par deux critiques à deux endroits de l'émission (deux coups de cœur, un autre
livre entre les deux) a **deux Passages**, un par citation.
_Avoid_: extrait, clip, séquence (comme synonyme)

**Titre du résumé**:
Le titre d'un livre tel que le LLM l'a écrit dans une ligne du résumé : un artefact brut,
qui ne change jamais, même quand le livre est validé sous un autre titre (« Peau d'ours »
au résumé, « Peau d'ourse » en base). Il sert à retrouver le livre d'une ligne du résumé,
jamais à l'afficher quand le livre est connu.
_Avoid_: titre extrait, titre original

**Titre du livre**:
Le titre du livre dans `livres`, celui qui fait foi une fois le livre validé ; c'est lui
qu'on affiche et dont on tire l'identité d'un Passage.
_Avoid_: titre validé (le titre validé n'est qu'une des étapes qui y mène)

**Auto-repérage**:
Le calcul automatique des Passages d'une émission à partir de ses Segments et de son résumé.
Il ne refait pas les Passages supprimés, remis à placer, corrigés ou figés, sauf si
l'utilisateur le relance en les lui rendant. Dans le code : repérage.
_Avoid_: repérage (à l'écran), détection, recalcul (à l'écran)

**Passage figé**:
Un Passage dont les deux bornes ont été jugées bonnes (cadenas fermé) : plus rien ne les
déplace, ni la main, ni la correction d'un voisin.
_Avoid_: Passage validé (« validé » dit qu'un livre est validé, pas ses bornes)

**Mot repère**:
Un mot significatif du titre ou de l'auteur d'un livre (hors mots vides et mots très
courts), que les animateurs répètent en début et en fin de Passage ; surligné dans la
transcription pour repérer ces bornes.
_Avoid_: mot-clé, tag

**Segment**:
Un morceau de la transcription d'un épisode, de quelques secondes, avec son instant de
début et de fin dans l'audio ; mis bout à bout, les segments d'un épisode redonnent sa
transcription. Le repérage des passages s'appuie sur eux.
_Avoid_: horodatage, timestamp, séquence

**Rectification**:
Un mot de la transcription montré et cherché sous l'orthographe du livre validé, là où
whisper l'avait mal entendu (« Godet » rectifié en « Gaudé ») ; elle ne vaut que pour les
livres validés de l'émission, ne remplace qu'un mot mal écrit (jamais un mot ajouté ou
retiré) et laisse intacte la transcription d'origine.
_Avoid_: correction (réservé aux Passages), substitution, transcription corrigée

**Clé d'écoute**:
Le secret partagé par le petit cercle des auditeurs, sans lequel l'audio des émissions
n'est pas écoutable depuis internet ; lmelp la remet sous forme de QR code, et la changer
oblige chacun à la reprendre.
_Avoid_: token, mot de passe, jeton

**Signalement**:
La remontée anonyme d'un auditeur qui juge un passage mal découpé ou mal attribué, avec
un motif et l'instant d'écoute où il l'a remarqué ; il reste ouvert jusqu'à ce que le
passage soit corrigé ou que le signalement soit rejeté.
_Avoid_: ticket, bug, réclamation

### Babelio

**Validation Babelio**:
Le geste explicite qui confronte, un par un, les livres d'une émission à Babelio et donne
à chacun un résultat (vérifié, suggestion, introuvable, bloqué, erreur) ; c'est la seule
occasion où lmelp interroge Babelio pour une émission.
_Avoid_: enrichissement Babelio (ce n'est plus une étape distincte)

**Cookie Babelio**:
Le cookie de session d'un navigateur connecté à Babelio, collé à la main ou envoyé par le
relai, sans lequel lmelp n'envoie aucune requête ; il est actif pendant une durée limitée
après son enregistrement, puis expiré.
_Avoid_: jstsToken (jeton facultatif, ce n'est pas le cookie), cookie navigateur

**Relai du cookie Babelio** (« le relai »):
L'extension Firefox qui envoie à lmelp le cookie Babelio du profil connecté à Babelio, à
chaque changement et à intervalle régulier ; seul ce profil peut relayer, et rien n'est
relayé tant qu'il n'est pas connecté.
_Avoid_: extension, cookie relay, relay

**Pause de validation**:
L'arrêt temporaire d'une validation Babelio quand le cookie Babelio expire en cours de
route : aucun livre n'est traité tant qu'un cookie actif n'est pas enregistré, puis la
validation reprend au livre interrompu. Un vrai refus de Babelio n'est jamais une pause.
_Avoid_: suspension, blocage (réservé au refus de Babelio)
