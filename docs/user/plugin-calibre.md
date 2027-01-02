# Plugin Calibre

Le plugin ajoute un bouton **lmelp** à Calibre. Il reçoit de lmelp le score et le lien
Babelio de vos livres. Il ne modifie aucun livre.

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
une extension », puis redémarrer Calibre.

## En cas de problème

| Ce qui se passe | Que faire |
|---|---|
| Le bouton n'apparaît pas | Redémarrer Calibre, puis regarder derrière le « ⋮ » à droite de la barre |
| Il n'y est toujours pas | Préférences › Interface › Barres d'outils : ajouter « lmelp » à la barre voulue |
| Le bouton disparaît quand la liseuse est branchée | Au même endroit, l'ajouter à « La barre d'outils principale quand un périphérique est connecté » |
| Calibre demande s'il faut quitter malgré des tâches en cours | Il attend encore la réponse de lmelp : quitter est sans risque |
| « Dernière version introuvable » sur la page de lmelp | Le backend de lmelp ne répond pas : recharger la page un peu plus tard |
