# Base de données - lmelp

## Vue d'ensemble

lmelp utilise MongoDB comme base de données principale pour stocker les informations des épisodes de podcast.

## Configuration

### Connection
```python
# URL par défaut
MONGODB_URL = "mongodb://localhost:27017"

# Base de données
DATABASE_NAME = "lmelp"

# Collection principale
COLLECTION_NAME = "episodes"
```

### Service MongoDB

```python
class MongoDBService:
    def __init__(self):
        self.client: Optional[AsyncIOMotorClient] = None
        self.database: Optional[AsyncIOMotorDatabase] = None
        self.collection: Optional[AsyncIOMotorCollection] = None
```

## Schéma des données

### Collection `episodes`

```json
{
  "_id": ObjectId("68a3911df8b628e552fdf11f"),
  "titre": "Les nouveaux livres de Simon Chevrier, Sylvain Tesson, Gaël Octavia (corrigé)",
  "titre_origin": "Les nouveaux livres de Simon Chevrier, Sylvain Tesson, Gaël Octavia, L...",
  "date": ISODate("2025-08-03T10:59:59.000Z"),
  "description": "durée : 00:51:36 - Le Masque et la Plume - par : Laurent Goumarre (description corrigée)",
  "description_origin": "durée : 00:51:36 - Le Masque et la Plume - par : Laurent Goumarre - Un...",
  "url": "https://proxycast.radiofrance.fr/e7ade132-cccd-4bcc-ba98-f620f9c4a0d0/...",
  "audio_rel_filename": "2025/14007-03.08.2025-ITEMA_2420925-2025F400TS0215-NET_MFI_28633905-6...",
  "transcription": " France Inter Le masque et la plume Un tour du monde sur des stacks, u...",
  "type": "livres",
  "duree": 3096
}
```

### Champs détaillés

| Champ | Type | Obligatoire | Description |
|-------|------|------------|-------------|
| `_id` | ObjectId | Oui | Identifiant unique MongoDB |
| `titre` | String | Oui | Titre de l'épisode (version corrigée si applicable) |
| `titre_origin` | String | Non | Titre original avant correction |
| `date` | Date | Oui | Date de diffusion |
| `description` | String | Oui | Description de l'épisode (version corrigée si applicable) |
| `description_origin` | String | Non | Description originale avant correction |
| `url` | String | Oui | URL de l'épisode audio |
| `audio_rel_filename` | String | Oui | Chemin relatif du fichier audio |
| `transcription` | String | Oui | Transcription de l'épisode |
| `type` | String | Oui | Type d'émission (livres, cinéma, etc.) |
| `duree` | Number | Oui | Durée en secondes |

### Types de données

```typescript
interface Episode {
  _id: ObjectId;
  titre: string;
  titre_origin?: string | null;
  date: Date;
  description: string;
  description_origin?: string | null;
  url: string;
  audio_rel_filename: string;
  transcription: string;
  type: string;
  duree: number;
}
```

### Collection `livres`

| Champ | Type | Description |
|-------|------|-------------|
| `titre` | String | Titre du livre |
| `auteur_id` | ObjectId | Auteur (`auteurs._id`), un seul par livre |
| `editeur` / `editeur_id` | String / ObjectId | Éditeur en texte ou référence à `editeurs` |
| `url_babelio` | String ou null | Fiche Babelio |
| `episodes` | Array de String | Ids des épisodes qui citent le livre |
| `avis_critiques` | Array de String | Ids des résumés (`avis_critiques._id`) qui le citent |

#### Validateur de schéma

MongoDB refuse tout élément qui n'est pas une chaîne dans `episodes` et `avis_critiques`,
quel que soit l'écrivain (backend, script, `mongosh`), ainsi que toute autre valeur qu'un
tableau (`null` compris). Un champ absent est accepté, les autres champs sont libres.

Le backend pose ce `$jsonSchema` à chaque démarrage
(`mongodb_service.poser_validateur_livres()`), en `validationLevel: moderate` : un document
déjà invalide reste modifiable, et n'est plus contrôlé tant qu'il n'est pas réparé. La pose
demande le droit `collMod` ; en cas d'échec, le backend démarre sans et journalise
« Validateur de schéma de livres non posé ».

```js
// mongosh : lire le validateur, puis compter les livres invalides
db.getCollectionInfos({ name: "livres" })[0].options
db.livres.countDocuments({ $or: [
  { episodes: { $elemMatch: { $not: { $type: "string" } } } },
  { avis_critiques: { $elemMatch: { $not: { $type: "string" } } } },
] })
```

### Collection `rss_download_logs` (Issue #295)

Un document par run de synchronisation RSS (`RssSyncService.sync()`), qu'il soit déclenché manuellement (UI) ou via un appel API externe (automatisation Automatisch/n8n).

```json
{
  "_id": ObjectId("..."),
  "started_at": ISODate("2026-09-06T12:53:25.453Z"),
  "finished_at": ISODate("2026-09-06T12:53:37.872Z"),
  "trigger": "manual",
  "status": "success",
  "feed_url": "https://radiofrance-podcast.net/podcast09/rss_14007.xml",
  "episodes": [
    {
      "titre": "Haenel, Bellanger, Rico, Kasischke, Joncour : quel livre faut-il lire cette semaine selon le Masque ?",
      "date": ISODate("2026-09-06T08:12:40.000Z"),
      "duree": 2807,
      "outcome": "downloaded",
      "episode_id": "6a9d6250028a2103fd86131a",
      "audio_downloaded": true,
      "error_message": null
    }
  ],
  "notification_sent": true,
  "error_message": null
}
```

| Champ | Type | Description |
|-------|------|-------------|
| `started_at` / `finished_at` | Date | Horodatage du run |
| `trigger` | String | `"manual"` (bouton UI `/rss-monitoring`) ou `"api"` (appel externe) |
| `status` | String | `"success"`, `"partial_error"` ou `"error"` (erreur globale, ex: flux RSS injoignable) |
| `feed_url` | String | URL du flux RSS interrogée |
| `episodes` | Array | Un élément par épisode candidat traité durant ce run |
| `episodes[].outcome` | String | `"downloaded"`, `"skipped_not_book"`, `"already_exists"`, `"skipped_too_short"` ou `"error"` |
| `notification_sent` | Boolean | `true` si au moins une notification ntfy.sh a été envoyée |

**Index recommandé** : `{"started_at": -1}` pour le tri "plus récent en premier" de la page `/rss-monitoring`, et un index sur `episodes.outcome` pour l'agrégation utilisée par `get_last_processed_episode_date()` (voir `docs/dev/rss-sync.md`).

### Collection `episode_segments`

Les Segments horodatés d'un épisode, issus du `.json` de whisper.cpp (`-oj`). Un document
par épisode, remplacé à chaque nouveau `.json`. Les Segments vides ou réduits à « ... »
(musique, silence) ne sont pas gardés.

```json
{
  "_id": ObjectId("..."),
  "episode_oid": "<id de l'épisode>",
  "segments": [
    {"debut_ms": 447200, "fin_ms": 451800, "texte": "On commence avec Le Fondateur…"}
  ],
  "updated_at": ISODate("2026-11-27T20:05:00Z")
}
```

| Champ | Type | Description |
|-------|------|-------------|
| `episode_oid` | String | Id de l'épisode (String, comme dans `avis_critiques`) |
| `segments[].debut_ms` / `fin_ms` | Int | Position dans l'audio de l'épisode, en ms |
| `segments[].texte` | String | Texte du Segment |

Ce document garde le texte de whisper et n'est jamais modifié à la lecture. L'affichage et
le repérage lisent les Segments **rectifiés** (`passages_service.segments_rectifies()`,
module pur `utils/rectification.py`), recalculés à chaque lecture. Chaque entrée validée du cache
livres-auteurs de l'émission (`status: "mongo"`) qui a un livre et un auteur en base (`book_id`, `author_id`)
donne deux paires : son `auteur` (écriture du résumé) face au `nom` de l'auteur en base, et
son `titre` face au `titre` du livre en base. Chaque paire est alignée mot à mot ; seuls les
mots **substitués** comptent, jamais un mot ajouté ou retiré (« Terrasse, où notre baiser… »
→ « Terrasses ou Notre long baiser… » rectifie « Terrasse » et n'ajoute pas « long »). Un mot
substitué n'est retenu qu'avec 3 lettres au moins (après `normalize_for_matching`) et s'il
ressemble au bon mot à l'écrit ou à l'oreille (`SEUIL_FAUTE`) : un autre auteur retenu à la
validation (« Henri Matisse » → « Pierre Courthion ») n'est pas une faute de whisper. Un mot
d'auteur est remplacé partout dans l'émission où il apparaît comme mot entier (« Godet » →
« Gaudé ») ; un mot de titre seulement là où un autre mot de 3 lettres au moins du même titre
est à 2 mots au plus (`VOISINAGE`) : « la terrasse d'un café » reste tel quel, et le titre
d'un seul mot « Comme » validé en « Cosme » ne rectifie rien. Un mot vide de titre
(`MOTS_VIDES_DE_TITRE` : article, déterminant, préposition, de part ou d'autre) n'est jamais
rectifié : « des » validé en « les » reste « des ». Un mot que deux paires
rectifient différemment n'est pas rectifié.
`GET /api/episodes/{id}/passages` renvoie les Segments rectifiés et la liste
`rectifications` : `{segment, position, whisper, rectifie}`, avec `segment` l'index du
Segment dans `segments` et `position` la place du mot dans le texte rectifié, en unités
UTF-16 (celles des chaînes JavaScript). Avec `segments=false`, ni Segments ni
`rectifications`.

### Collection `passages`

Un document par Passage : la portion de l'audio d'une émission où les critiques parlent
d'un livre. Les Passages sont repérés automatiquement (`utils/reperage_passages.py`) à
partir des Segments et du résumé (`avis_critiques.summary`), et recalculés par
`passages_service.recalculer()`.

```json
{
  "_id": ObjectId("..."),
  "episode_oid": "<id de l'épisode>",
  "titre": "Le Fondateur",
  "livre_oid": "<id du livre>",
  "debut_ms": 447200,
  "fin_ms": 803400,
  "origine": "auto",
  "supprime": false,
  "updated_at": ISODate("2026-11-27T20:05:00Z")
}
```

| Champ | Type | Description |
|-------|------|-------------|
| `episode_oid` | String | Id de l'épisode |
| `titre` | String | Titre du livre tel que le résumé le cite ; avec `episode_oid`, identifie le Passage tant que le livre n'est pas validé |
| `livre_oid` | String ou null | Id du livre (`livres._id` en String), posé au recalcul dès que le livre est en base |
| `debut_ms` / `fin_ms` | Int | Bornes du Passage dans l'audio, à l'heure exacte d'un Segment |
| `origine` | String | `"auto"` (repéré) ou `"corrige"` (borné à la main) |
| `supprime` | Boolean | Passage retiré à la main, conservé pour qu'un recalcul ne le recrée pas |
| `place_main` | Boolean | Livre sans Passage déposé à la main sur un trou |
| `fige` | Boolean | Bornes confirmées à la main : plus rien ne les déplace (ni correction directe, ni voisin corrigé) ; figer passe aussi le Passage en `corrige` |
| `critique` | String | Présent sur une citation autre que la première d'un livre cité par plusieurs critiques : le critique de la ligne du résumé, qui distingue ce Passage de celui de la première citation |
| `partage_critique` | String | Avec `partage_avec` : le `critique` du Passage de référence, quand le livre de référence a deux Passages de même titre (vide sinon) |
| `a_placer` | Boolean | Passage repéré retiré pour être redéposé ailleurs (« remettre à placer ») : gardé avec `supprime: true`, donc ni recalculé ni exporté, et son livre est listé « à placer » (raison `non_repere`) ; le dépôt du livre remplace ce document |

La section (débattu ou coup de cœur) et l'auteur ne sont pas stockés : ils se lisent dans
le résumé. Un recalcul refait les Passages `auto` et garde les Passages `corrige` ou
`supprime` ; un Passage `auto` voisin s'arrête aux bornes d'un Passage corrigé.

**Livres d'une émission dont le résumé a changé.** Sauvegarder un nouveau résumé retire
l'épisode (et l'avis) de tous les livres de l'émission (`$pull` sur `livres.episodes` et
`livres.avis_critiques`) et note leurs ids dans `avis_critiques.livres_detaches`
(`[ObjectId]`, cumulés d'une sauvegarde à l'autre), sans rien supprimer. Un livre revalidé
se rattache au même document : il garde son `_id`, donc ses Passages corrigés
(`passages.livre_oid`). Quand toute l'émission est validée, les livres restés détachés
sont purgés (`mongodb_service.purger_livres_detaches()`) : leurs Passages de l'émission et
les `signalements` de ces Passages sont supprimés, puis le livre s'il n'a plus aucun
épisode (son id quitte `auteurs.livres`), puis l'auteur s'il n'a plus aucun livre. Un livre
cité par une autre émission est seulement délié. `livres_detaches` est ensuite vidé. La
réponse de `POST /api/avis-critiques/save` liste dans `livres_non_cites` les livres de
l'ancien résumé que le nouveau ne cite plus. Les livres déjà orphelins se retirent par
`POST /api/emissions/{id}/livres-orphelins/retirer` (`{"livre_oids": [...]}`), même purge ;
un livre qu'un avis cite encore, ou qui n'est plus lié à l'épisode, est ignoré.

**Un livre cité par plusieurs critiques** (un coup de cœur d'Olivia puis de Michel, avec
un autre livre entre les deux) a un Passage par citation. Une citation est un couple
(livre, critique) : la première citation du résumé n'a pas de champ `critique`, les
suivantes (critique différent) portent le leur ; une ligne du même critique n'ajoute pas de
citation. Le repérage place chaque citation, un livre « sans Passage » est listé une fois par
citation sans Passage (avec son `critique`), et `POST /api/episodes/{id}/passages`
(`titre`, `debut_ms`, `fin_ms`, `critique` facultatif) dépose la citation désignée. Un
Passage ne se partage jamais avec un autre Passage du même livre. Tous les Passages du
livre sont rendus par `GET /api/livres/{id}/passages`, chacun avec son `critique`.

À la lecture (`GET /api/episodes/{id}/passages`), un Passage ou un livre sans Passage lié à
un livre en base porte le titre de `livres` et le nom de `auteurs` (`titre`, `auteur`), et
le titre du résumé dans `titre_resume`. Chaque Passage rendu porte aussi `verifie` : vrai
s'il est figé ou si son émission est validée (`passages_valides_le`) ; ce champ n'est pas
stocké. `GET /api/livres/{id}/passages` le rend aussi, et `POST /api/livres/passages-resume`
(`{"livre_ids": [...]}`, 1000 ids au plus) rend d'un coup tous les Passages de plusieurs livres,
par date, sans segments : `{livre_id: [Passage, ...]}`, liste vide pour un livre sans Passage.
Chaque émission n'y est lue qu'une fois. Les pages sans contexte d'émission (Palmarès,
OnKindle, Mes recommandations, Auteur) s'en servent pour le bouton de lecture. Un dépôt reconnaît le livre par l'un ou l'autre et
stocke le titre du résumé.

Le livre d'un Passage se retrouve à la lecture et au recalcul : un livre est connu sous le titre extrait du résumé, le titre suggéré et le
titre validé (`livresauteurs_cache`), et sous son titre en base (`livres` liés à
l'épisode par `episodes`), qui reste quand un nouveau résumé vide le cache. La validation
réécrit le résumé avec le titre validé : un Passage corrigé garde le titre d'origine et son
livre est retrouvé par ces noms. Un livre a au plus un Passage par émission. Un Passage dont le
livre n'est plus dans le résumé (titre écarté) n'est pas rendu ; il revient, avec sa
correction, si le titre est rétabli.

Le repérage est recalculé quand les Segments arrivent, quand un nouveau résumé est
enregistré, quand un titre est écarté ou rétabli et quand un livre est validé
(`POST /api/livres-auteurs/validate-suggestion`). Les deux routes qui enregistrent un
résumé ou valident un livre le lancent hors de la boucle d'événements
(`asyncio.to_thread`) ; un échec est journalisé sans faire échouer l'action.

**Mesurer, puis rattraper le stock** : deux scripts se lancent à la main contre une base
(`--mongo-url`, défaut `$MONGODB_URL` ; `--base`, défaut `masque_et_la_plume` ; `--episode`
répétable pour viser des émissions).

- `scripts/mesure_reperage_passages.py` calcule, sans écrire, les Passages que
  `recalculer()` poserait (`passages_service.passages_calcules()`) pour chaque émission qui a des
  Segments et un résumé, sans puis avec Rectification, et compare chaque Passage repéré à
  son Passage corrigé à la main (Passages trouvés, livres sans Passage, écarts des bornes,
  émissions améliorées et dégradées). Il ne lit la base qu'en lecture seule et se relance
  autant qu'il faut, y compris contre la prod.
- `scripts/rattrapage_passages.py` recalcule les Passages de chaque émission qui a des
  Segments, par `passages_service.recalculer()` : les Passages corrigés, figés et supprimés
  restent intacts, seuls les Passages `auto` sont refaits. Sans `--ecrire`, il liste les
  émissions visées et n'écrit rien. Avec `--ecrire`, il finit par un compte rendu
  (émissions traitées, erreurs avec leur `episode_oid`) ; une erreur sur une émission
  n'arrête pas les suivantes, et le code de sortie vaut 1 s'il y en a eu.

Le rattrapage est un geste manuel, fait une fois, **après lecture des chiffres de la
mesure** sur la même base : il remplace les Passages `auto` de toutes les émissions, ce que
seule une mesure jugée bonne justifie. Aucun bouton ne le lance, et la page de correction
des passages n'écrit jamais en base à l'ouverture.

```bash
python scripts/mesure_reperage_passages.py --mongo-url mongodb://<hôte>:<port>
python scripts/rattrapage_passages.py --mongo-url mongodb://<hôte>:<port>           # liste
python scripts/rattrapage_passages.py --mongo-url mongodb://<hôte>:<port> --ecrire  # écrit
```

**Corrections à la main** (`CorrectionPassages`, page « Correction des passages ») : deux
Passages voisins partagent une frontière. Déplacer le début d'un Passage déplace la fin du
précédent s'ils se touchaient ou s'ils se chevaucheraient ; un trou entre eux reste un trou
(symétriquement pour la fin). Un début se pose au début d'un Segment, une fin au début ou à
la fin d'un Segment ; une borne ailleurs, ou qui casserait l'ordre des Passages, est refusée,
et un Passage supprimé ne se déplace pas. Un livre sans Passage se dépose dans un trou : entre
deux Passages, avant le premier (depuis 0) ou après le dernier (jusqu'à la fin du dernier
Segment). Il va jusqu'à la fin du trou et commence au début du trou ou au début d'une
phrase du trou. Un livre déposé à la main peut occuper tout l'espace libre autour de lui,
ou seulement sa première ou sa dernière partie (coupure à la phrase la plus proche du
milieu) ; sans voisin, cet espace va jusqu'au début ou à la fin de l'émission. Un Passage
figé (`fige`) refuse toute correction (bornes, suppression, remise à placer, occupation) ;
un voisin figé ne suit jamais une frontière : un trou s'ouvre, et une borne qui le
chevaucherait est refusée. Restaurer un Passage qui chevauche un Passage figé arrête le
Passage restauré à la borne du figé. `POST /api/passages/{id}/figer` et `/defiger` ne
retirent pas la validation. Supprimer un Passage, le restaurer
(son voisin rogné passe alors en `corrige`) ou toute autre correction passe les Passages
touchés en `corrige` et retire la validation de l'émission ; elle ne relance pas le
repérage.

**Rejouer le repérage** : `POST /api/episodes/{id}/passages/rejouer` (sans body) supprime les
documents `supprime: true` de l'émission, `a_placer` compris, puis appelle `recalculer()` et
retire la validation. Les Passages `corrige` (dont figés et placés à la main) sont conservés.
Sans Segments, 422 et rien n'est supprimé ; émission inconnue, 404. Dans la réponse de
`GET /api/episodes/{id}/passages`, `sans_passage[].a_placer` distingue un livre remis à placer
d'un livre jamais repéré.

**Passage partagé** : un livre peut renvoyer au Passage d'un voisin que les critiques
présentent d'un seul tenant. Son document (le **suiveur**) porte `partage_avec` (titre du
résumé du livre de référence, stable d'un recalcul à l'autre) et `partage_rang` (ordre des
livres du groupe), et une **copie** des `debut_ms`, `fin_ms` et `fige` de la référence,
recopiés après chaque écriture (`PassagesService.synchroniser_partages`) : l'export
lmelp-mobile, qui lit `livre_oid` et les bornes dans MongoDB, ne voit qu'un Passage
ordinaire. La référence est la dernière carte du groupe et n'est jamais elle-même suiveuse ;
si elle disparaît (titre écarté, recalcul), le suiveur perd `partage_avec` et garde ses
bornes. Le repérage partage seul un Passage repéré de moins de 2 s (`PARTAGE_AUTO_MS`) qui
touche le suivant. `GET /api/episodes/{id}/passages` rend, pour chaque Passage,
`partage_avec` (id de la référence, ou `null`), y compris dans `supprimes`. Les voisins,
trous et frontières ne comptent que les références ; déplacer une borne, figer ou occuper
sur un suiveur agit sur la référence ; supprimer, restaurer ou remettre à placer agit sur tout
le groupe. `POST /api/passages/{id}/lier` (`id` = dernière carte du groupe du dessus) fait
valoir le Passage du suivant pour les deux livres (union des bornes) ; il est refusé si un
trou de `TOLERANCE_CONTACT_MS` (10 ms) ou plus les sépare, si l'un est figé ou s'il n'y a
pas de suivant. `POST /api/passages/{id}/delier` (`id` = carte au-dessus de la coupure)
coupe le Passage partagé en deux à la phrase la plus proche du milieu ; il est refusé si le
Passage est figé ou trop court. Les deux répondent 404 ou 422 comme les autres corrections.

**Validation** : `episodes.passages_valides_le` (Date) marque une émission dont les Passages
ont été vérifiés (pastille 🟢). Une émission avec Segments sans ce champ est en cours (🔵)
si un de ses Passages est `corrige` ou supprimé, à vérifier (🟠) sinon ; une émission sans
Segments est 🔴. `GET /api/passages/statuts` rend `valide`, `en_cours` ou `a_verifier`, et
`GET /api/episodes/{id}/passages` le champ `statut`.

### Collection `signalements`

Signalements anonymes d'un Passage mal découpé, envoyés depuis le lecteur de lmelp ou de
lmelp-mobile (relayés par lmelp-streaming). Aucune donnée d'auditeur n'est stockée.

| Champ | Type | Description |
|-------|------|-------------|
| `episode_oid` | String | Épisode du Passage |
| `livre_oid` | String | Livre du Passage : avec l'épisode, il désigne le Passage (son `_id` change à chaque recalcul) |
| `debut_ms` / `fin_ms` | Int | Bornes du Passage écouté par l'auditeur |
| `motif` | String | `debut_trop_tot`, `fin_trop_tot`, `deborde`, `mauvais_livre` ou `autre` |
| `instant_ms` | Int | Instant d'écoute au moment du signalement |
| `commentaire` | String \| null | Commentaire facultatif, 500 caractères au plus |
| `cree_le` | Date | Date du signalement |
| `source` | String | `web` ou `mobile` (en-tête `X-Lmelp-Source: mobile` posé par lmelp-streaming) |
| `etat` | String | `ouvert`, `corrige` ou `rejete` |
| `clos_le` | Date | Date de clôture (absente tant que le signalement est ouvert) |

Un signalement se clôt en `corrige` quand le Passage de son livre est corrigé à la main
(toute correction de « Correction des passages », y compris le voisin qui suit une borne,
figer le Passage et redéposer son livre sur un trou), quand l'émission est validée (tous ses
signalements ouverts), et en `rejete` par `POST /api/signalements/{id}/rejeter`. Un
recalcul du repérage ne le clôt jamais ; défiger ou retirer la validation ne rouvre rien.
Routes : `POST /api/signalements` (201, 400 corps invalide, 404 pas de Passage pour cet
épisode et ce livre), `GET /api/signalements` (ouverts, avec les bornes écoutées et les
bornes actuelles), `GET /api/signalements/compte`.

### Collection `parametres`

Réglages de l'application, un document par réglage, identifié par son `_id`.

**Clé d'écoute** (`_id: "cle_ecoute"`, ADR 0003) : la clé partagée par les auditeurs de
lmelp-mobile, créée au démarrage du backend si elle n'existe pas.

| Champ | Type | Description |
|-------|------|-------------|
| `_id` | String | `"cle_ecoute"` |
| `cle` | String | Clé en service (`secrets.token_urlsafe(24)`, 32 caractères) |
| `creee_le` | Date | Création de la clé en service |
| `changements` | Array<Date> | Date de chaque invalidation ; les anciennes clés ne sont jamais gardées |

Routes : `GET /api/cle-ecoute` (page « Configuration mobile »), `POST /api/cle-ecoute/invalider`
(nouvelle clé, l'ancienne est refusée aussitôt) et `GET /api/cle-ecoute/verifier`, la
sous-requête `auth_request` de lmelp-streaming : 204 si la clé reçue en en-tête
`X-Lmelp-Cle` ou en paramètre `?cle=` est la bonne, 403 sinon.

## Opérations CRUD

### Create (Insertion)

```python
async def insert_episode(self, episode_data: dict) -> str:
    """Insère un nouvel épisode."""
    result = await self.collection.insert_one(episode_data)
    return str(result.inserted_id)
```

### Read (Lecture)

```python
# Tous les épisodes
async def get_all_episodes(self) -> list[dict]:
    """Récupère tous les épisodes."""
    cursor = self.collection.find({})
    return await cursor.to_list(length=None)

# Épisode par ID
async def get_episode_by_id(self, episode_id: str) -> Optional[dict]:
    """Récupère un épisode par son ID."""
    return await self.collection.find_one({"_id": ObjectId(episode_id)})
```

### Update (Mise à jour)

```python
# Nouvelle logique de correction des titres
async def update_episode_title_new(self, episode_id: str, titre_corrige: str) -> bool:
    """Met à jour le titre d'un épisode avec sauvegarde de l'original."""
    # Récupérer l'épisode existant
    existing_episode = await self.collection.find_one({"_id": ObjectId(episode_id)})
    if not existing_episode:
        return False

    # Préparer les données de mise à jour
    update_data = {"titre": titre_corrige}

    # Sauvegarder l'original seulement si pas déjà fait
    if "titre_origin" not in existing_episode or existing_episode["titre_origin"] is None:
        update_data["titre_origin"] = existing_episode.get("titre")

    result = await self.collection.update_one(
        {"_id": ObjectId(episode_id)},
        {"$set": update_data}
    )
    return result.modified_count > 0

# Nouvelle logique de correction des descriptions
async def update_episode_description_new(self, episode_id: str, description_corrigee: str) -> bool:
    """Met à jour la description d'un épisode avec sauvegarde de l'originale."""
    # Récupérer l'épisode existant
    existing_episode = await self.collection.find_one({"_id": ObjectId(episode_id)})
    if not existing_episode:
        return False

    # Préparer les données de mise à jour
    update_data = {"description": description_corrigee}

    # Sauvegarder l'original seulement si pas déjà fait
    if "description_origin" not in existing_episode or existing_episode["description_origin"] is None:
        update_data["description_origin"] = existing_episode.get("description")

    result = await self.collection.update_one(
        {"_id": ObjectId(episode_id)},
        {"$set": update_data}
    )
    return result.modified_count > 0
```

### Delete (Suppression)

```python
async def delete_episode(self, episode_id: str) -> bool:
    """Supprime un épisode."""
    result = await self.collection.delete_one({"_id": ObjectId(episode_id)})
    return result.deleted_count > 0
```

## Index recommandés

### Index existants

```javascript
// Index par défaut sur _id
{ "_id": 1 }
```

### Index à créer pour les performances

```javascript
// Index sur la date (tri chronologique)
db.episodes.createIndex({ "date": -1 })

// Index sur le type (filtrage par émission)
db.episodes.createIndex({ "type": 1 })

// Index composé pour recherche avancée
db.episodes.createIndex({
  "type": 1,
  "date": -1
})

// Index texte pour recherche full-text
db.episodes.createIndex({
  "titre": "text",
  "description": "text",
  "transcription": "text"
}, {
  "weights": {
    "titre": 10,
    "description": 5,
    "transcription": 1
  }
})
```

### Commandes d'indexation

```bash
# Se connecter à MongoDB
mongosh

# Utiliser la base lmelp
use lmelp

# Créer les index
db.episodes.createIndex({ "date": -1 })
db.episodes.createIndex({ "type": 1 })
db.episodes.createIndex({ "type": 1, "date": -1 })

# Vérifier les index
db.episodes.getIndexes()
```

## Requêtes courantes

### Statistiques de base

```javascript
// Nombre total d'épisodes
db.episodes.countDocuments()

// Répartition par type
db.episodes.aggregate([
  { $group: { _id: "$type", count: { $sum: 1 } } },
  { $sort: { count: -1 } }
])

// Épisodes avec titre corrigé
db.episodes.countDocuments({ "titre_origin": { $ne: null, $exists: true } })

// Épisodes avec description corrigée
db.episodes.countDocuments({ "description_origin": { $ne: null, $exists: true } })
```

### Recherche et filtrage

```javascript
// Épisodes récents (30 derniers jours)
db.episodes.find({
  "date": { $gte: new Date(Date.now() - 30*24*60*60*1000) }
}).sort({ "date": -1 })

// Épisodes par type
db.episodes.find({ "type": "livres" }).sort({ "date": -1 })

// Recherche textuelle
db.episodes.find({
  $text: { $search: "Simon Chevrier" }
})

// Épisodes longs (> 1 heure)
db.episodes.find({ "duree": { $gt: 3600 } })
```

### Agrégations avancées

```javascript
// Durée moyenne par type
db.episodes.aggregate([
  { $group: {
    _id: "$type",
    avgDuration: { $avg: "$duree" },
    count: { $sum: 1 }
  }},
  { $sort: { avgDuration: -1 } }
])

// Évolution temporelle des épisodes
db.episodes.aggregate([
  { $group: {
    _id: {
      year: { $year: "$date" },
      month: { $month: "$date" }
    },
    count: { $sum: 1 }
  }},
  { $sort: { "_id.year": 1, "_id.month": 1 } }
])
```

## Gestion de la connexion

### Cycle de vie

```python
class MongoDBService:
    async def connect(self):
        """Établit la connexion MongoDB."""
        try:
            self.client = AsyncIOMotorClient(MONGODB_URL)
            self.database = self.client[DATABASE_NAME]
            self.collection = self.database[COLLECTION_NAME]

            # Test de connexion
            await self.client.admin.command('ismaster')
            print("Connexion MongoDB établie")
        except Exception as e:
            print(f"Erreur connexion MongoDB: {e}")
            raise

    async def disconnect(self):
        """Ferme la connexion MongoDB."""
        if self.client:
            self.client.close()
            print("Connexion MongoDB fermée")
```

### Gestion d'erreurs

```python
async def get_episode_by_id(self, episode_id: str) -> Optional[dict]:
    try:
        return await self.collection.find_one({"_id": ObjectId(episode_id)})
    except InvalidId:
        print(f"ID MongoDB invalide: {episode_id}")
        return None
    except Exception as e:
        print(f"Erreur lecture épisode {episode_id}: {e}")
        raise
```

## Logique des corrections (Refactorisée)

### Nouvelle approche de stockage des corrections

Depuis la version refactorisée, le système de corrections utilise une nouvelle logique :

#### Principe
- **Champs principaux** : `titre` et `description` contiennent toujours les versions à afficher (originales ou corrigées)
- **Champs de sauvegarde** : `titre_origin` et `description_origin` conservent les versions originales seulement quand une correction est faite
- **Avantage** : Les autres applications (lmelp, moteur de recherche) utilisent automatiquement les versions corrigées sans modification

#### Comportement lors des corrections

```python
# Première correction d'un titre
# Avant : { "titre": "Titre original" }
# Après : {
#   "titre": "Titre corrigé",
#   "titre_origin": "Titre original"
# }

# Corrections suivantes
# Avant : { "titre": "Titre corrigé", "titre_origin": "Titre original" }
# Après : {
#   "titre": "Nouveau titre corrigé",
#   "titre_origin": "Titre original"  # <- Préservé
# }
```

#### Identification des épisodes corrigés

```javascript
// Épisodes avec titre corrigé
db.episodes.find({ "titre_origin": { $exists: true, $ne: null } })

// Épisodes avec description corrigée
db.episodes.find({ "description_origin": { $exists: true, $ne: null } })

// Statistiques des corrections
db.episodes.aggregate([
  {
    $group: {
      _id: null,
      total: { $sum: 1 },
      titres_corriges: {
        $sum: {
          $cond: [
            { $and: [{ $exists: ["$titre_origin"] }, { $ne: ["$titre_origin", null] }] },
            1, 0
          ]
        }
      },
      descriptions_corrigees: {
        $sum: {
          $cond: [
            { $and: [{ $exists: ["$description_origin"] }, { $ne: ["$description_origin", null] }] },
            1, 0
          ]
        }
      }
    }
  }
])
```

### Compatibilité ascendante

La nouvelle logique maintient la compatibilité avec les épisodes existants :
- Les épisodes sans corrections n'ont pas de champs `*_origin`
- Les anciens champs `titre_corrige` et `description_corrigee` sont dépréciés mais peuvent coexister temporairement
- Migration progressive possible sans interruption de service

## Migration des données

### Scripts de migration

```python
# Migration: Ajouter champ description_corrigee
async def migrate_add_description_corrigee():
    result = await collection.update_many(
        {"description_corrigee": {"$exists": False}},
        {"$set": {"description_corrigee": None}}
    )
    print(f"Migration: {result.modified_count} documents mis à jour")

# Migration: Normaliser les types
async def migrate_normalize_types():
    type_mapping = {
        "Livres": "livres",
        "Cinema": "cinema",
        "Musique": "musique"
    }

    for old_type, new_type in type_mapping.items():
        result = await collection.update_many(
            {"type": old_type},
            {"$set": {"type": new_type}}
        )
        print(f"Migration: {old_type} -> {new_type} ({result.modified_count} docs)")
```

### Sauvegarde et restauration

```bash
# Sauvegarde complète
mongodump --db lmelp --out ./backup/

# Restauration
mongorestore --db lmelp ./backup/lmelp/

# Export JSON
mongoexport --db lmelp --collection episodes --out episodes.json --pretty

# Import JSON
mongoimport --db lmelp --collection episodes --file episodes.json
```

## Performance et optimisation

### Monitoring

```javascript
// Statistiques de la collection
db.episodes.stats()

// Plans d'exécution des requêtes
db.episodes.find({ "type": "livres" }).explain("executionStats")

// Index utilization
db.episodes.aggregate([{ $indexStats: {} }])
```

### Optimisation des requêtes

```python
# Projection pour limiter les données
async def get_episodes_summary(self):
    """Récupère uniquement les champs essentiels."""
    cursor = self.collection.find(
        {},
        {"_id": 1, "titre": 1, "date": 1, "type": 1}
    )
    return await cursor.to_list(length=None)

# Pagination
async def get_episodes_paginated(self, page: int = 1, limit: int = 20):
    """Pagination des résultats."""
    skip = (page - 1) * limit
    cursor = self.collection.find({}).skip(skip).limit(limit)
    return await cursor.to_list(length=limit)
```

## Sécurité

### Authentification (à implémenter)

```python
# Configuration recommandée pour production
client = AsyncIOMotorClient(
    "mongodb://username:password@localhost:27017", # pragma: allowlist secret
    authSource="admin",
    authMechanism="SCRAM-SHA-256"
)
```

### Bonnes pratiques

1. **Validation des ObjectId** avant les requêtes
2. **Limitation des projections** pour réduire le trafic
3. **Index appropriés** pour toutes les requêtes fréquentes
4. **Monitoring des performances** avec `explain()`
5. **Sauvegarde régulière** des données critiques
6. **Gestion des types de données** : vérifier le type réel retourné par les opérations MongoDB (voir section Type Handling ci-dessous)

### Type Handling - distinct() vs find()

**IMPORTANT**: Les opérations MongoDB peuvent retourner des types différents selon la méthode utilisée.

#### Problème courant

```python
# ❌ ERREUR: Assumer que distinct() retourne le même type que find()
episode_ids_from_distinct = collection.distinct("episode_oid")  # Peut retourner strings!
episode_ids_from_find = {ep["_id"] for ep in episodes.find()}    # Retourne ObjectId

# Intersection vide si les types ne matchent pas
intersection = set(episode_ids_from_distinct) & episode_ids_from_find  # 0 éléments!
```

#### Solution

```python
# ✅ CORRECT: Conversion explicite basée sur inspection des données réelles
from bson import ObjectId

# Vérifier le type réel avec MCP tools ou inspection manuelle
# Exemple: mcp__MongoDB__aggregate pour voir le type retourné

episode_ids_from_distinct = {
    ObjectId(ep_id) if isinstance(ep_id, str) else ep_id
    for ep_id in collection.distinct("episode_oid")
    if ep_id is not None
}

episode_ids_from_find = {ep["_id"] for ep in episodes.find()}
intersection = episode_ids_from_distinct & episode_ids_from_find  # Fonctionne!
```

#### Recommandations

1. **Toujours inspecter les données réelles** avant d'implémenter des comparaisons ou set operations
2. **Utiliser les MCP MongoDB tools** pour vérifier les types retournés: `mcp__MongoDB__find`, `mcp__MongoDB__aggregate`
3. **Documenter les conversions** dans le code avec des commentaires explicites
4. **Créer des mocks de tests** basés sur les types réels, pas sur des suppositions

## Troubleshooting

### Problèmes courants

```python
# Connexion refusée
# Solution: Vérifier que MongoDB est démarré
systemctl status mongod

# ObjectId invalide
# Solution: Validation avant conversion
from bson import ObjectId
from bson.errors import InvalidId

try:
    oid = ObjectId(episode_id)
except InvalidId:
    raise HTTPException(status_code=400, detail="ID invalide")

# Collection vide
# Solution: Vérifier le nom de la collection et database
db.listCollections()
```

### Logs et debugging

```python
import logging

# Activer les logs MongoDB
logging.getLogger('motor').setLevel(logging.DEBUG)

# Logs des requêtes
async def get_episode_by_id(self, episode_id: str):
    logger.info(f"Recherche épisode ID: {episode_id}")
    result = await self.collection.find_one({"_id": ObjectId(episode_id)})
    logger.info(f"Résultat: {'trouvé' if result else 'non trouvé'}")
    return result
```
