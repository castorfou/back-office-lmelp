# Extraction des Livres et Auteurs

La fonctionnalité d'extraction permet d'identifier et de cataloguer les livres, auteurs et éditeurs mentionnés dans les avis critiques du Masque et la Plume en analysant les tableaux markdown structurés des résumés d'épisodes.

## Accès à la fonctionnalité

1. **Navigation** : Cliquez sur "Livres et Auteurs" dans le menu principal
2. **URL directe** : `/livres-auteurs`

## Vue d'ensemble

### Informations affichées

La page présente un tableau avec quatre colonnes :

- **Auteur** : Nom de l'auteur du livre
- **Titre** : Titre du livre
- **Éditeur** : Maison d'édition (peut être vide si non mentionné)
- **Validation Babelio** : Vérification automatique des données via l'API Babelio

### Statistiques simplifiées

En haut de page, vous trouverez deux types de compteurs :

#### Nombre de livres extraits
Un compteur indique le nombre total de livres extraits de l'épisode sélectionné.

#### Statistiques de validation (livres au programme)
Pour les livres au programme (livres discutés + coups de cœur), un compteur détaillé affiche leur statut de validation :

**Format** : `— au programme : X traités, Y suggested, Z not found`

- **Traités** : Livres déjà sauvegardés dans MongoDB (statut `mongo`)
- **Suggested** : Livres avec suggestions Babelio en attente de validation
- **Not found** : Livres non trouvés sur Babelio, nécessitant une saisie manuelle

**Exemple** : `10 livre(s) extrait(s) — au programme : 6 traités, 2 suggested, 2 not found`

Cet affichage permet de suivre rapidement la progression du traitement des livres d'un épisode.

## Navigation et fonctionnalités

### Sélection d'épisode

Commencez par choisir un épisode dans la liste déroulante "Choisir un épisode avec avis critiques". Seuls les épisodes ayant des avis critiques analysés sont disponibles.

#### Indicateurs visuels de statut

Chaque épisode dans la liste déroulante affiche une pastille de couleur indiquant son statut de traitement :

- **🟢 Pastille verte** : Épisode traité - tous les livres ont été validés et intégrés dans les collections MongoDB
- **⚪ Pastille grise** : Épisode non traité - aucun livre n'a encore été analysé ou intégré
- **🔴 Pastille rouge** : Épisode avec problèmes - certains livres ont des données incomplètes nécessitant une révision manuelle, ou un livre du résumé n'est pas encore traité (affiché « À valider » alors que les autres sont « ✅ Traité »)

La légende **Statuts des épisodes**, juste sous le sélecteur, rappelle la signification de ces pastilles.

La pastille de l'épisode affiché se met à jour dès qu'une action change son état
(**Valider avec Babelio**, validation d'une suggestion, ajout manuel, livre traité ou
écarté), sans recharger la page.

Sous la légende viennent les **Détails de l'épisode** (titre et description, repliés), puis le bloc Babelio (bouton **Valider avec Babelio** et panneau **🔑 Cookie Babelio**), juste au-dessus de la liste des livres.

Ces indicateurs permettent d'identifier rapidement les épisodes nécessitant une attention particulière et de suivre la progression du traitement global des avis critiques.

### Lien vers la page RadioFrance

Lorsqu'un épisode est sélectionné, un logo cliquable "Le Masque et la Plume" apparaît dans la section "Détails de l'épisode" si la page officielle RadioFrance est disponible.

**Fonctionnement** :
- **Auto-détection** : L'URL de la page RadioFrance est automatiquement recherchée et sauvegardée lors de la première consultation
- **Logo cliquable** : Cliquez sur le logo pour ouvrir la page officielle dans un nouvel onglet
- **Accès rapide** : Permet de consulter l'épisode complet sur radiofrance.fr
- **Émission complète garantie** : Le système sélectionne toujours la page de l'émission complète et non les clips de livres individuels publiés par RadioFrance

Cette fonctionnalité facilite l'accès à la source originale de l'émission pour vérifier les informations ou écouter l'épisode complet.

### Tri du tableau
Cliquez sur les en-têtes de colonnes pour trier :
- **Auteur** : tri alphabétique des noms d'auteurs
- **Titre** : tri alphabétique des titres de livres
- **Éditeur** : tri alphabétique des éditeurs
- **⏱ Émission** : ordre de l'émission (heure de début du Passage), les livres sans Passage
  à la fin. C'est le tri par défaut quand l'émission a ses Passages.

Le tri bascule entre croissant (↑) et décroissant (↓) à chaque clic.

### Écouter l'émission

Quand l'émission a une transcription horodatée, chaque livre a un **Passage** : la portion
de l'audio où les critiques en parlent (voir [Correction des passages](correction-passages.md)).

- La colonne **⏱ Émission** donne l'heure de début du Passage de chaque livre.
- Un rond **▶** devant le titre joue son Passage, y compris pour un livre pas encore validé :
  on écoute ce que les critiques disent d'un titre douteux avant de le chercher sur Babelio.
  Un second clic met la lecture en pause.
- Un rond **○** signale un livre sans Passage : un clic met en évidence la liste « À placer ».
- La section **Écouter l'émission**, sous le tableau, reprend la page « Correction des
  passages » : lecteur, frise, cartes et transcription complète. Le ▶ d'une ligne y amène, sur
  le Passage du livre. On y corrige les bornes, on y place un livre manquant et on y valide
  les Passages de l'émission (**✅ Valider les Passages**) sans quitter la page.

Valider un livre relance l'auto-repérage des Passages de l'émission. Seuls les Passages repérés
automatiquement sont refaits : un Passage corrigé ou figé garde ses bornes, et un Passage
supprimé ne revient pas.

### Recherche
Utilisez la barre de recherche pour filtrer instantanément par :
- Nom d'auteur
- Titre de livre
- Nom d'éditeur

La recherche est instantanée et insensible à la casse.

## Validation Babelio

### Vue d'ensemble
Chaque ligne du tableau dispose d'une colonne "Validation Babelio" qui affiche le résultat de la vérification de l'auteur et du titre sur Babelio.com.

### Indicateurs visuels

La validation affiche différents statuts :

- **✅ Validé** : Les données correspondent parfaitement à la base Babelio
- **🔄 Suggestion** : Babelio propose une correction (ex: "Michel Houellebeck" → "Michel Houellebecq")
- **❓ Non trouvé** : Aucune correspondance trouvée sur Babelio
- **⚠️ Erreur** : Problème technique (bouton **↻ Réessayer**)
- **⏳ Vérification...** : Validation en cours
- **○ À valider** : Livre pas encore vérifié sur Babelio (bouton **🔍 Babelio** pour le vérifier seul)

### Validation sur demande

Ouvrir la page ou changer d'épisode **n'envoie aucune requête à Babelio** : chaque cellule affiche le statut déjà enregistré. Babelio transforme ses refus (403) en ban de l'IP pendant environ 24 h, donc chaque appel doit venir d'un geste explicite :

- **🔍 Valider avec Babelio** : affiché quand des livres de l'épisode ne sont pas encore validés ; valide les livres un par un, ce qui fournit aussi leur URL et leur éditeur Babelio. Pendant la validation :
    - le bouton affiche l'avancement et le temps restant du cookie (« ⏳ Validation 3/9 — titre · cookie ~2 min ») ;
    - chaque ligne prend son statut dès que son livre est validé, et la ligne du livre en cours affiche « Vérification... » ;
    - un livre bloqué (403) ou en erreur garde ce statut jusqu'à la prochaine validation ou au changement d'épisode, sans être enregistré ;
    - le changement d'épisode est désactivé
- **Pause de validation** : si le cookie Babelio expire en cours de route, la validation se met en pause avant d'envoyer la moindre requête (« ⏸ En pause — cookie expiré (5/9) ») et le panneau cookie s'ouvre. Dès qu'un cookie frais est enregistré, elle reprend au livre interrompu. **⏹ Arrêter** enregistre les livres déjà validés et laisse les autres « À valider ». Un vrai refus de Babelio (403) ne met pas en pause : le livre passe « Bloqué (403) »
- **🔄 Relancer la validation** : sur la ligne du panneau **🔑 Cookie Babelio**, toujours visible ; revalide les livres de l'épisode qui ne sont pas encore en base. Les livres déjà en base (✅ Traité) gardent leur statut et ne repassent pas par Babelio : seule la génération d'un nouveau résumé peut les remettre en cause
- **Cookie requis** : tant que le cookie Babelio n'est pas actif (absent ou périmé), ces deux boutons sont grisés. Ils se grisent d'eux-mêmes quand le cookie expire, et se réactivent dès qu'un cookie frais est enregistré. Sans cette règle, **🔄** viderait le cache de l'épisode puis échouerait en 403
- **🔍 Babelio** dans une cellule (ou **↻ Réessayer** après une erreur) : vérifie ce seul livre. Même garde-fou que **Valider avec Babelio** : grisé sans cookie actif, et un essai d'une seconde vérifie que Babelio est joignable avant d'envoyer la requête (bandeau du ban IP sinon)
- **Rate limiting** : le serveur espace les requêtes vers Babelio (`BABELIO_FAIR_SEC`)
- **Suggestions** : Affichage des corrections proposées à côté des données originales
- **Retry** : Possibilité de relancer une vérification en cas d'erreur

### Cas d'usage

- **Détection d'erreurs** : Identifier rapidement les fautes de transcription Whisper
- **Correction automatique** : Voir les suggestions de correction orthographique
- **Validation qualité** : S'assurer de la fiabilité des données extraites

### Supprimer une détection erronée

Le bouton **🗑️ Supprimer**, sur chaque livre pas encore en base, retire un titre détecté par erreur : livre mentionné en passant, ou ligne du résumé qui ne désigne pas un livre (toute une collection, par exemple).

Le titre est écarté durablement de l'émission : ni le rafraîchissement du cache ni l'extraction des avis ne le recréent. Il apparaît dans la liste « Titres écartés » de la [page Émissions](emissions.md#titres-du-resume-qui-ne-sont-pas-des-livres), d'où on peut le rétablir.

## Source et fiabilité des données

### Extraction des tableaux markdown
Les livres sont extraits automatiquement en analysant les tableaux markdown des résumés d'épisodes stockés dans la base de données. L'extraction parse deux sections :

1. **"LIVRES DISCUTÉS AU PROGRAMME"** : Livres principaux de l'émission
2. **"COUPS DE CŒUR DES CRITIQUES"** : Recommandations des critiques

### Fiabilité
L'extraction étant basée sur l'analyse de tableaux structurés, elle est généralement fiable mais peut présenter des limites :
- Dépendance à la structure markdown correcte
- Éditeurs parfois non mentionnés dans les tableaux d'origine
- Variations possibles dans la présentation des noms

En cas de données manifestement erronées, contactez l'administrateur.

## Cas d'usage typiques

### Explorer les livres d'un épisode
1. Sélectionnez un épisode dans la liste déroulante
2. Le tableau affiche tous les livres mentionnés dans cet épisode (programme + coups de cœur)

### Recherche par auteur
1. Sélectionnez d'abord un épisode
2. Tapez le nom de l'auteur dans la barre de recherche
3. Les résultats se filtrent automatiquement

### Tri et organisation
1. Cliquez sur "Auteur" pour trier alphabétiquement par nom d'auteur
2. Cliquez sur "Titre" pour trier par titre de livre
3. Cliquez sur "Éditeur" pour regrouper par maison d'édition

## Limitations actuelles

- **Par épisode** : Il faut sélectionner un épisode à la fois pour voir ses livres
- **Données disponibles** : Seuls les épisodes avec avis critiques analysés sont inclus
- **Informations limitées** : Affichage simple auteur/titre/éditeur uniquement
- **Éditeurs manquants** : Certains livres peuvent ne pas avoir d'éditeur mentionné

## Gestion des Collections (Nouveauté - Issue #66)

### Vue d'ensemble

Le système de gestion des collections automatise la création et la maintenance des collections `auteurs` et `livres` dans MongoDB à partir des livres extraits et validés via Babelio.

### Fonctionnalités principales

#### Statistiques en temps réel
La page affiche des compteurs automatiquement mis à jour :
- **Épisodes non traités** : Nombre d'épisodes avec avis critiques non encore analysés
- **Couples en base** : Livres/auteurs déjà présents dans les collections MongoDB
- **Avis critiques analysés** : Nombre d'avis critiques distincts ayant été traités et analysés
- **Couples suggérés non en base** : Livres avec corrections Babelio proposées, en attente de validation manuelle
- **Couples non trouvés non en base** : Livres non trouvés sur Babelio, nécessitant une saisie manuelle

#### Traitement automatique des livres validés
Un bouton "Traiter automatiquement les livres validés" permet de :
- Créer automatiquement les auteurs et livres validés par Babelio dans les collections MongoDB
- Maintenir les références croisées entre collections
- Éviter les doublons grâce à la vérification existence avant création
- Marquer automatiquement les livres traités avec le statut "mongo" (en base)

#### Auto-remplissage via URL Babelio
Pour faciliter la saisie, les modales de validation et d'ajout manuel proposent un champ optionnel "URL Babelio" :

**Fonctionnement** :
- Collez une URL Babelio d'un livre (ex: `https://www.babelio.com/livres/Houellebecq-Les-Particules-elementaires/2172`)
- Après 1 seconde, l'extraction automatique remplit les champs :
  - **Titre** : Titre complet du livre
  - **Auteur** : Nom de l'auteur (prénom et nom correctement espacés)
  - **Éditeur** : Maison d'édition
- Une indication "Chargement..." s'affiche pendant l'extraction
- Les champs restent modifiables après auto-remplissage

**Cookie Babelio dans la modale** : dès qu'une URL est saisie, le panneau **🔑 Cookie Babelio** apparaît dans l'encadré URL.
- Cookie actif : le panneau tient sur une ligne, replié.
- Cookie absent ou périmé, ou extraction refusée (403) : le panneau s'ouvre avec le champ de saisie. Collez un cookie frais et enregistrez : l'extraction se relance avec l'URL déjà saisie.
- Sans URL, le panneau n'apparaît pas : l'ajout ou la validation n'interroge pas Babelio, et reste possible quel que soit l'état du cookie.
- Une page Babelio déjà lue dans les 24 h est servie depuis le cache du serveur, même avec un cookie périmé.

**Avantages** :
- Gain de temps pour la saisie de nouvelles données
- Garantit l'exactitude des informations (source Babelio)
- Évite les erreurs de frappe
- Utile pour les livres avec titres longs ou noms complexes

**Remarque** : Cette fonctionnalité effectue uniquement une extraction de données sans mise à jour de la base. La sauvegarde se fait lors de la validation du formulaire.

#### Validation manuelle des suggestions
Pour les livres avec corrections proposées par Babelio :
- Interface de validation permettant d'accepter ou modifier les suggestions
- Champ optionnel "URL Babelio" pour auto-remplissage des informations
- Sauvegarde des données corrigées dans les collections MongoDB
- Mise à jour du statut de validation

#### Ajout manuel des livres non trouvés
Pour les livres non identifiés par Babelio :
- Formulaire de saisie manuelle des informations (auteur, titre, éditeur)
- Champ optionnel "URL Babelio" pour auto-remplissage rapide
- Création forcée dans les collections avec marquage spécial
- Traçabilité des ajouts manuels

### Architecture technique

#### Collections MongoDB créées
- **`auteurs`** : Collection dédiée aux auteurs avec références vers leurs livres
- **`livres`** : Collection dédiée aux livres avec références vers épisodes et avis critiques

#### Intégration avec les données existantes
- Liaison avec la collection `episodes` existante
- Liaison avec la collection `avis_critiques` existante
- Maintien de la cohérence référentielle

#### Modèles de données

**Auteur** :
```json
{
  "_id": "ObjectId",
  "nom": "Michel Houellebecq",
  "livres": ["ObjectId_livre_1", "ObjectId_livre_2"],
  "created_at": "2024-01-01T10:00:00Z",
  "updated_at": "2024-01-01T10:00:00Z"
}
```

**Livre** :
```json
{
  "_id": "ObjectId",
  "titre": "Les Particules élémentaires",
  "auteur_id": "ObjectId_auteur",
  "editeur": "Flammarion",
  "episodes": ["ObjectId_episode_1"],
  "avis_critiques": ["ObjectId_avis_1", "ObjectId_avis_2"],
  "created_at": "2024-01-01T10:00:00Z",
  "updated_at": "2024-01-01T10:00:00Z"
}
```

### Utilisation recommandée

#### Workflow de traitement des livres
1. **Extraction** : Utiliser la fonctionnalité d'extraction pour identifier les livres d'un épisode
2. **Validation Babelio** : Cliquer sur « 🔍 Valider avec Babelio » (après avoir collé un cookie frais)
3. **Traitement automatique** : Cliquer sur "Traiter automatiquement" pour les livres vérifiés
4. **Validation manuelle** : Traiter individuellement les suggestions Babelio
5. **Saisie manuelle** : Compléter les informations des livres non trouvés

#### Bonnes pratiques
- Traiter régulièrement les livres vérifiés pour maintenir les collections à jour
- Vérifier les suggestions Babelio avant validation pour assurer la qualité
- Documenter les raisons des ajouts manuels pour traçabilité
- Surveiller les statistiques pour identifier les épisodes nécessitant traitement

### Évolutions prévues

Les prochaines améliorations incluront :
- **Vue globale** : Affichage de tous les livres de tous les épisodes
- **✅ Sauvegarde corrections** : Intégration des corrections Babelio dans MongoDB (IMPLÉMENTÉ)
- **✅ Interface d'administration** : Validation manuelle des extractions (IMPLÉMENTÉ)
- **Enrichissement** : Ajout d'images de couverture, résumés détaillés, et métadonnées
- **Export de données** : Possibilité d'exporter les listes en CSV ou autres formats
- **Tableau de bord** : Interface de monitoring des collections et statistiques avancées
