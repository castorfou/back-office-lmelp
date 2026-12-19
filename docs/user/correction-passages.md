# Correction des passages

Un **Passage** est la portion de l'audio d'une émission où les critiques parlent d'un livre.
Les Passages sont repérés automatiquement (l'**auto-repérage**) à partir de la transcription horodatée (les
**Segments**) et du résumé de l'émission. La page **Correction des passages**
(`/correction-passages`, tableau de bord → « Correction de la base ») sert à vérifier et
corriger leurs bornes.

## Choisir une émission

Le sélecteur liste toutes les émissions, avec une pastille :

| Pastille | Signification |
|---|---|
| 🟢 | Passages validés |
| 🔵 | En cours : au moins une correction, pas encore validée |
| 🟠 | Passages à vérifier, aucune correction |
| 🔴 | Pas de Segments horodatés : rien à corriger tant que l'émission n'est pas retranscrite |

**Précédent** passe à l'émission plus ancienne, **Suivant** à la plus récente. La page s'ouvre
sur la première émission qui a des Segments.

## Lire la page

- **Lecteur** : lecture/pause, sauts de −60, −30, −10, +10, +30 et +60 s, position dans
  l'émission. Ouvrir la page arrête le lecteur fixé en bas des autres pages.
- **Frise** (en haut) : les Passages de l'émission, dans l'ordre. Un clic sur un Passage amène
  le texte à son début. Les **trous** (hachurés) sont des zones qu'aucun Passage ne couvre,
  y compris avant le premier Passage et après le dernier ; le bouton ▶ d'un trou l'écoute. Un
  trou de plus de 2 min entre deux livres est encadré en orange : un livre manque
  probablement (le générique et la fin de l'émission ne sont jamais signalés).
- **Fenêtre de la frise** : **Émission** montre toute l'émission ; **20 min**, **10 min** et
  **5 min** agrandissent la frise, qui défile alors horizontalement. Un Passage court devient
  assez large pour être saisi et glissé. La frise zoomée se centre sur le Passage choisi et
  suit la lecture.
- **Cartes** (à gauche) : une par Passage, avec l'auteur (en petit) devant le titre, sa durée,
  son origine (« repéré auto » ou « corrigé »), son début ⇤ et sa fin ⇥. Pour un livre
  validé, le titre et l'auteur sont ceux de la base, même si le résumé citait un autre titre.
  - un clic sur le titre amène la transcription au début du Passage ; son infobulle donne le
    titre en entier, utile quand la carte le coupe ;
  - 🎧 écoute les 15 premières ou dernières secondes ; ▶ écoute tout le Passage et devient
    ⏸ pendant la lecture (un clic met en pause, un nouveau clic reprend où elle s'était
    arrêtée) ;
  - ⚠️ signale un Passage de moins de 30 s ;
  - ↗ ouvre la fiche du livre ; un titre en italique marqué « à valider » est le titre du
    résumé d'un livre pas encore validé, sans fiche.
- **Transcription** (à droite) : chaque Segment avec son heure, les bandeaux de début et de
  fin de chaque Passage, et le Segment en cours de lecture surligné. Un clic sur un Segment
  lance la lecture à cet endroit.
- **Mots rectifiés** : un nom d'auteur ou un mot de titre que whisper a mal écrit est
  montré sous l'écriture du livre validé, souligné en pointillé ; le survol affiche ce que
  whisper avait écrit (« whisper : Godet » sous « Gaudé »). Un mot de titre n'est rectifié
  qu'à côté d'un autre mot du même titre (« Terrasse » ou « Notre baiser… » devient
  « Terrasses », pas « la terrasse d'un café »), et jamais un petit mot (« des », « tes »,
  « sur ») ; aucun mot n'est ajouté ni retiré. Seuls
  les livres validés de l'émission rectifient la transcription, et la transcription stockée
  reste celle de whisper.
- **Mots repères** : quand on sélectionne un Passage (un clic sur sa carte), les mots de son
  titre et de son auteur sont surlignés dans toute la transcription, dans la couleur du
  Passage. Les animateurs les rappellent en début et en fin de Passage : ils aident à repérer
  les bornes. Les petits mots (le, de, au, les…) et les mots de moins de 3 lettres ne sont pas
  surlignés ; la casse et les accents n'ont pas d'importance. Un Passage figé 🔒 n'est pas
  surligné, rien n'est surligné dans les phrases couvertes par un Passage figé (le Passage
  sélectionné ne peut pas s'y trouver), et sans Passage sélectionné rien ne l'est. Le surlignage suit le titre et l'auteur
  du livre quand on les corrige (page Livres et Auteurs). Pour deux livres d'un seul tenant,
  les mots des deux livres sont surlignés.
- **Barre de la transcription** (à l'extrême droite) : elle représente toute la transcription,
  et sa poignée grise la partie visible. Glisser la poignée, ou cliquer sur la barre, amène le
  texte à cet endroit ; la molette fonctionne comme d'habitude. Les traits colorés sont les
  mots surlignés du Passage sélectionné : ils montrent d'un coup d'œil où ses bornes se
  trouvent.
- **Poignée** (la barre verticale entre les cartes et la transcription) : la glisser élargit
  les cartes pour lire les titres longs ; un double-clic revient à la largeur d'origine. La
  largeur choisie est retenue par le navigateur, pour cette page comme pour la section
  « Écouter l'émission » de Livres et Auteurs.

## Corriger

Chaque correction est enregistrée aussitôt. Elle passe les Passages touchés en « corrigé » :
l'auto-repérage ne les modifiera plus. Elle retire aussi la validation de l'émission
(🟢 → 🟠). Une correction refusée n'a aucun effet ; sa raison s'affiche quelques secondes dans un
bandeau rouge sous les boutons de lecture, et reste écrite dans le **journal des actions**, sous la
page.

### Déplacer une borne

**Avec une poignée sur la frise** : une poignée ┃ marque chaque frontière entre deux Passages qui
se touchent (noire) et chaque bord de trou, ainsi que le début et la fin de l'émission (orange).

- La glisser déplace la borne : elle se cale sur la phrase la plus proche, et le texte défile
  jusqu'à cette phrase, surlignée ; l'heure et le début de la phrase s'affichent au-dessus
  de la frise, à côté des boutons de fenêtre.
- Une fois la poignée lâchée ou cliquée, **← / →** passent à la phrase précédente ou suivante,
  pour un réglage fin.
- **Entrée**, ou un clic ailleurs, enregistre ; **Échap** remet la borne où elle était.
- Une poignée de frontière déplace à la fois la fin du Passage de gauche et le début de celui de
  droite ; une poignée de bord de trou ne déplace que sa borne, et peut aller jusqu'au Passage
  voisin pour refermer le trou.

**Avec 📍** : cliquer 📍 à côté du début ou de la fin d'une carte, puis cliquer le Segment où le livre
commence ou finit. La borne prend l'heure exacte du Segment (son début pour un début de
Passage, sa fin pour une fin).

Deux Passages qui se touchent partagent leur frontière : déplacer le début d'un Passage
déplace la fin du précédent, et inversement. Un trou entre deux Passages reste un trou.

### Figer un Passage

Quand les deux bornes d'un Passage sont bonnes, 🔓 (en-tête de sa carte) le **fige** : 🔒.
Plus rien ne déplace ses bornes : il n'a plus de poignée, ni 📍, ni ⤴, ni ✕, et son bloc ne se
glisse plus. Corriger un voisin ne le fait pas bouger : si les deux se touchaient, la
poignée du voisin ne déplace que la borne du voisin et ouvre un trou ; une borne qui
chevaucherait le Passage figé est refusée. Un clic sur 🔒 le défige.

Figer passe le Passage en « corrigé » mais ne retire pas la validation de l'émission.

### Supprimer et restaurer

✕ supprime un Passage qui n'en est pas un, après confirmation. La suppression est conservée :
l'auto-repérage ne le recrée pas. Le Passage apparaît sous les cartes avec un bouton
**Restaurer**.

### Remettre un Passage à sa place

La frontière partagée suppose que les livres sont dans le bon ordre : une borne ne peut pas
faire passer un Passage avant ou après son voisin. Si un Passage n'est pas à sa place dans
l'ordre de l'émission, il faut d'abord le **remettre à placer**, puis le redéposer au bon
endroit, et seulement ensuite ajuster les bornes :

- bouton **⤴** de sa carte, ou glisser son bloc de la frise vers la liste « À placer » ;
- le Passage est retiré : un trou s'ouvre à sa place et son livre rejoint « À placer » ;
  l'auto-repérage ne le recrée pas ;
- pour ouvrir un trou au bon endroit, déplacer la borne d'un voisin qui ne touche pas un
  autre Passage, ou remettre à placer ce voisin aussi ;
- déposer ensuite le livre sur ce trou (voir ci-dessous).

### Deux livres d'un seul tenant

Quand les critiques présentent deux livres d'un seul tenant, ils partagent le même Passage :
les bornes se corrigent une seule fois, et la frise montre un seul bloc avec un livre par
ligne. L'auto-repérage le fait seul quand un Passage repéré dure moins de 2 s et touche le suivant.

Entre deux Passages qui se touchent (sans trou), une chaîne chevauche la jonction :

- **chaîne grise** : les deux livres ont chacun leur Passage ; un clic les **lie** et le Passage
  du livre suivant vaut pour les deux (union des deux Passages) ;
- **chaîne bleue** : les livres partagent le Passage ; un clic le **coupe en deux** à la phrase
  la plus proche du milieu, chaque livre garde sa moitié ;
- grisée, la chaîne indique un Passage figé : il faut d'abord le défiger.

Dans un groupe, les boutons de contrôle et les bornes (début et fin de l'ensemble) ne
figurent que sur la dernière carte. ✕ supprime tous les livres du groupe, ⤴ les remet tous à
placer, et **Restaurer** les rétablit ensemble.

### Placer un livre manquant

La liste **À placer** reprend les livres du résumé que l'auto-repérage n'a pas trouvés. Glisser un
livre :

- sur un trou de la frise : il prend tout le trou (y compris le trou avant le premier livre
  ou après le dernier, qui va jusqu'au bout de l'émission) ;
- sur une phrase d'un trou dans la transcription : il commence à cette phrase et va jusqu'à
  la fin du trou.

Un livre placé à la main est marqué ✋ sur la frise. Un clic dessus ouvre son menu :
**Tout le trou**, **Première partie**, **Dernière partie** (coupure à la phrase la plus
proche du milieu), ou **Remettre à placer**. On peut aussi le glisser de la frise vers la
liste « À placer ».

Un trou peut rester vide : le sommaire, le courrier ou le générique n'appartiennent à aucun
livre.

## Rejouer l'auto-repérage

L'auto-repérage tourne seul quand une transcription arrive, quand un livre est validé et
quand un résumé est enregistré. Il ne recrée jamais un Passage supprimé ou remis à placer, même
si les Segments ont été remplacés depuis (audio retranscrit après un fichier tronqué).

**🔄 Rejouer l'auto-repérage**, à côté du bouton de validation, lui rend ces Passages :

- les Passages supprimés et les livres remis à placer sont cherchés à nouveau, sans garantie
  d'être trouvés ;
- les Passages automatiques sont recalculés ;
- les Passages corrigés, placés à la main ou figés ne bougent pas ;
- la validation de l'émission est retirée.

Une confirmation compte les Passages supprimés et remis à placer. Une émission sans Segments
est refusée. Pour refaire une correction, supprimer le Passage puis rejouer l'auto-repérage.

## Valider

Le bouton de validation s'active quand tous les Passages sont figés sur un livre traité. À
cet instant il rebondit : il ne reste plus qu'à valider.

**✅ Valider les Passages** marque l'émission comme vérifiée (🟢). Un second clic retire la
validation. Toute correction ultérieure la retire aussi (🔵). Le même bouton figure dans la
section « Écouter l'émission » de la page Livres et Auteurs.

## Passages vérifiés

Un Passage est **vérifié** quand son émission est validée ou qu'il est figé (🔒). Sur les
pages Émission et Livre, son rond d'écoute **▶** est alors rempli d'or au lieu de blanc, et
son infobulle se termine par « — Passage vérifié ». Dans le lecteur fixé en bas de page, un
Passage vérifié affiche **✓ Passage vérifié** à la place du bouton ⚠️ de signalement.
