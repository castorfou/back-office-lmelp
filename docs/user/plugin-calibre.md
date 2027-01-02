# Plugin Calibre

Le plugin ajoute un bouton **lmelp** à Calibre. Il reçoit de lmelp le score et le lien
Babelio de vos livres, et montre ceux à lire ensuite. Il ne modifie aucun livre.

Il faut Calibre 9 ou plus, et que l'ordinateur puisse ouvrir lmelp dans un navigateur.

## Installer

1. Ouvrir lmelp **sur l'ordinateur où se trouve Calibre**, à l'adresse habituelle. Cette
   adresse est inscrite dans le plugin téléchargé.
2. Tableau de bord → « Applis et extensions » → **Plugin Calibre**, puis
   « Télécharger le ZIP ». Ne pas le décompresser.
3. Dans Calibre, ouvrir Préférences › Avancé › Extensions, cliquer sur « Charger une
   extension à partir d'un fichier », choisir le ZIP et confirmer.
4. Calibre demande où ajouter « lmelp ». Sélectionner les deux premières lignes :
    - « La barre d'outils principale » ;
    - « La barre d'outils principale quand un périphérique est connecté », pour garder le
      bouton quand la liseuse est branchée.
5. Redémarrer Calibre.

Le bouton est le dernier de la barre. Si la fenêtre est étroite, il se trouve derrière le
« ⋮ » à droite.

## Recevoir les scores

Le plugin demande les scores à chaque démarrage de Calibre. Pour les redemander, par exemple
après avoir noté un livre : **lmelp › Actualiser**. Une notification donne le résultat.

Une note donnée dans Calibre compte une fois arrivée dans lmelp, donc après la synchronisation
de la bibliothèque.

Le menu dit où en sont les scores :

| Le menu affiche | Ce que cela veut dire |
|---|---|
| Scores du 2 janvier 2027 à 14:32 | Date de la dernière réponse de lmelp |
| Actualisation en cours… | Calibre reste utilisable pendant ce temps |
| lmelp injoignable, scores du … | Pas de réponse : lmelp est arrêté, ou l'adresse ou le réseau ne convient pas |
| Erreur de lmelp, scores du … | L'adresse répond, mais sans donner les scores : lmelp n'a pas pu lire ses données, n'est pas à jour, ou ce n'est pas l'adresse de lmelp |
| Adresse de lmelp à renseigner dans Réglages… | Aucune adresse n'est enregistrée |

Après une panne, les derniers scores reçus et leur date sont gardés.

## Choisir sa prochaine lecture

**lmelp › Mes recommandations** réduit la liste de Calibre aux livres à lire, triés par score.
C'est la vraie liste : l'envoi vers la liseuse et les autres commandes de Calibre fonctionnent.

La première fois, Calibre demande l'accord pour ajouter deux colonnes, « Score lmelp » et
« Masque », puis propose de redémarrer. Ces colonnes ne sont remplies que dans la vue ; elles
restent masquées dans la liste habituelle.

### Les livres proposés

Les 20 meilleurs scores parmi les livres de la bibliothèque virtuelle ouverte qui :

- ont été notés par au moins deux critiques du Masque ;
- ne sont pas lus : ni colonne Read à « Oui », ni étiquette `lu` ;
- n'ont pas l'étiquette `onkindle`.

La case **Inclure un seul critique** ajoute les livres notés par un seul critique, sans retirer
aucun des 20. Calibre garde ce choix.

La colonne « Masque » donne la moyenne des critiques et leur nombre : `8.5 (4)`.

### Le bandeau

Au-dessus de la liste, le bandeau donne le nombre de livres, la date des scores et l'état de
lmelp. « 20 recommandations sur 27 » : 27 livres conviennent, les 20 premiers sont affichés.

| Bouton | Effet |
|---|---|
| Fiche lmelp | Ouvre la page du livre sélectionné dans le navigateur |
| Actualiser | Redemande les scores ; la liste reste affichée pendant ce temps |
| Quitter la vue | Rend la liste d'avant |

### Quitter la vue

Cliquer sur « Quitter la vue », ou à nouveau sur **lmelp › Mes recommandations**. Les colonnes, le
tri, la recherche, les livres marqués et la sélection redeviennent ceux d'avant.

Lancer une recherche, ou changer de bibliothèque virtuelle, fait aussi quitter la vue : les
colonnes et le tri reviennent, et la recherche reste. Fermer Calibre pendant la vue est sans
conséquence sur les colonnes.

Un livre envoyé vers la liseuse reste dans la vue tant qu'il n'a pas l'étiquette `onkindle`.

La vue vaut pour la bibliothèque Calibre que lit lmelp. Dans une autre, elle montrerait de
mauvais livres.

## Changer l'adresse de lmelp

Dans Calibre : **lmelp › Réglages…**. L'adresse est celle que vous ouvrez dans le
navigateur, sans rien après le nom du serveur ou le port :

- `https://lmelp.exemple.fr`
- `http://192.168.1.10:8080`

Une adresse mal écrite est refusée et la fenêtre reste ouverte. Une nouvelle adresse redemande
aussitôt les scores.

## Mettre à jour

Télécharger le nouveau ZIP et le charger de la même façon, puis redémarrer Calibre.
L'adresse des réglages est gardée, et le bouton reste à sa place.

La page de lmelp affiche la version proposée. Celle qui est installée se lit dans
Préférences › Avancé › Extensions.

## Désinstaller

Dans Préférences › Avancé › Extensions, sélectionner « lmelp », cliquer sur « Supprimer
une extension », puis redémarrer Calibre. Les deux colonnes de la vue se suppriment dans
Préférences › Interface › Ajouter vos propres colonnes.

## En cas de problème

| Ce qui se passe | Que faire |
|---|---|
| Le bouton n'apparaît pas | Redémarrer Calibre, puis regarder derrière le « ⋮ » à droite de la barre |
| Il n'y est toujours pas | Préférences › Interface › Barres d'outils : ajouter « lmelp » à la barre voulue |
| Le bouton disparaît quand la liseuse est branchée | Au même endroit, l'ajouter à « La barre d'outils principale quand un périphérique est connecté » |
| « Mes recommandations » est grisé | Calibre montre le contenu de la liseuse : revenir à la bibliothèque |
| « Mes recommandations » propose encore de redémarrer | Les colonnes sont ajoutées, mais Calibre ne les montre qu'après un redémarrage |
| Calibre demande s'il faut quitter malgré des tâches en cours | Il attend encore la réponse de lmelp : quitter est sans risque |
| « Dernière version introuvable » sur la page de lmelp | Le backend de lmelp ne répond pas : recharger la page un peu plus tard |
