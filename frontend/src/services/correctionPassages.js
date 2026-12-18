/**
 * Page « Correction des passages » : état de l'émission ouverte, corrections
 * et lecteur de page (Issue #427, prototype validé dans #398, #400, #401).
 *
 * Le serveur fait foi : chaque correction part à l'API, qui applique les règles
 * (frontière partagée, bornes à l'heure d'un Segment, dépôt dans un trou) et
 * renvoie l'état de l'émission, que la page affiche tel quel. Une correction
 * refusée laisse l'état inchangé ; sa raison va au journal et s'affiche quelques
 * secondes dans un bandeau.
 *
 * Les heures sont en secondes dans la page (comme dans le prototype) et en
 * millisecondes à l'API ; une borne garde l'heure exacte de son Segment.
 */
import { reactive } from 'vue';
import { passagesService } from './api.js';

export const etat = reactive({
  ep: null, // { id, segments, passages, supprimes, livresSansPassage, valide, journal }
  statuts: {}, // episode_id -> 'valide' | 'en_cours' | 'a_verifier'
  choisi: null, // id du Passage mis en avant
  glisse: null, // livre « À placer » en cours de glisser
  retour: null, // livre placé à la main glissé vers « À placer »
  refus: null, // raison de la dernière correction refusée, affichée dans le bandeau
});

export const PASSAGE_COURT_S = 30;
export const TROU_LONG_S = 120;
export const DUREE_BANDEAU_MS = 8000;

const enSecondes = (ms) => ms / 1000;
const enMs = (s) => Math.round(s * 1000);

const versPage = (p) => ({ ...p, debut: enSecondes(p.debut_ms), fin: enSecondes(p.fin_ms) });

/** Applique un état renvoyé par l'API ; les Segments ne changent pas. */
function appliquer(data) {
  const ep = etat.ep;
  ep.passages = data.passages.map(versPage);
  ep.supprimes = data.supprimes;
  // un livre dont le Passage est supprimé se restaure : il n'est pas « À placer »
  ep.livresSansPassage = data.sans_passage.filter((l) => l.raison === 'non_repere');
  ep.valide = data.valide;
  etat.statuts[ep.id] = data.statut || (data.valide ? 'valide' : 'a_verifier');
  // une couleur par Passage, gardée tant que la page reste sur l'émission
  for (const p of ep.passages) {
    if (!(p.id in ep.couleurs)) ep.couleurs[p.id] = Object.keys(ep.couleurs).length;
  }
}

let finBandeau = null;

/** Affiche (ou efface, avec `null`) le bandeau ; un nouveau refus relance sa durée. */
function signalerRefus(raison) {
  clearTimeout(finBandeau);
  etat.refus = raison;
  if (raison) finBandeau = setTimeout(() => (etat.refus = null), DUREE_BANDEAU_MS);
}

function parSegment(rectifications) {
  const par = {};
  for (const r of rectifications) (par[r.segment] ||= []).push(r);
  return par;
}

export function charger(episodeId, data) {
  signalerRefus(null);
  etat.ep = reactive({
    id: episodeId,
    segments: data.segments.map(([debut, fin, texte]) => [enSecondes(debut), enSecondes(fin), texte]),
    // mots rectifiés, par index de Segment : { position, whisper, rectifie }
    rectifications: parSegment(data.rectifications || []),
    passages: [],
    supprimes: [],
    livresSansPassage: [],
    valide: false,
    couleurs: {},
    journal: [],
  });
  appliquer(data);
  etat.choisi = null;
}

/** Relit l'état de l'émission ouverte (sans Segments), par exemple après une validation de livre. */
export function actualiser(episodeId, data) {
  if (etat.ep?.id === episodeId) appliquer(data);
}

export function fermer() {
  signalerRefus(null);
  etat.ep = null;
  etat.choisi = null;
  etat.glisse = null;
  etat.retour = null;
}

const log = (msg) => etat.ep.journal.unshift(`${new Date().toLocaleTimeString()} — ${msg}`);

export const fmt = (s) => {
  if (s == null || Number.isNaN(s)) return '—';
  const v = Math.max(0, Math.floor(s)); // affichage tronqué ; les bornes gardent les centièmes du Segment
  return `${String(Math.floor(v / 60)).padStart(2, '0')}:${String(v % 60).padStart(2, '0')}`;
};

const PALETTE = ['#1e88e5', '#43a047', '#8e24aa', '#f4511e', '#00897b', '#6d4c41', '#c0ca33', '#d81b60', '#3949ab', '#fb8c00'];
export const couleur = (p) => {
  const i = etat.ep?.couleurs[p.id] ?? 0;
  return PALETTE[i % PALETTE.length];
};

// Un livre qui partage le Passage d'un voisin (`partage_avec`) n'a ni bloc ni carte : le
// Passage de référence les porte tous les deux (Issue #435).
export const visibles = () => (etat.ep?.passages || [])
  .filter((p) => !p.partage_avec)
  .sort((a, b) => a.debut - b.debut);

/** Toutes les cartes dans l'ordre de l'émission : un livre lié précède le Passage qu'il partage. */
export const cartes = () => [...(etat.ep?.passages || [])].sort((a, b) => a.debut - b.debut);

/** Le Passage qui porte les bornes d'un livre : le sien, ou celui qu'il partage. */
export const refDe = (p) => (p.partage_avec
  ? etat.ep.passages.find((x) => x.id === p.partage_avec) || p
  : p);

/**
 * Chaîne entre une carte et la suivante : liée si les deux livres partagent un Passage
 * (la cliquer coupe le Passage en deux) ; déliée si leurs Passages se touchent (la cliquer
 * les lie) ; absente s'il y a un trou entre les deux. Désactivée si un Passage est figé.
 */
export function jonction(p, suivant) {
  const reference = refDe(p);
  if (refDe(suivant).id === reference.id) return { lie: true, desactive: !!reference.fige };
  if (suivant.debut - p.fin >= CONTACT_S) return null;
  return { lie: false, desactive: !!(p.fige || refDe(suivant).fige) };
}

/**
 * Où en est l'émission avant sa validation : chaque livre compte pour un Passage (un livre
 * qui partage les bornes d'un autre est figé quand sa référence l'est), et un Passage ne se
 * fige que sur un livre traité (relié à sa fiche). Le serveur applique la même règle.
 */
export function bilanFigeage() {
  const toutes = cartes();
  const figes = toutes.filter((p) => refDe(p).fige).length;
  const sansLivre = toutes.filter((p) => !p.livre_id);
  return { total: toutes.length, figes, sansLivre, validable: figes === toutes.length && !sansLivre.length };
}

/** Un Passage se fige quand tous ses livres (lui et ceux qui le partagent) sont traités. */
export const peutFiger = (p) => [p, ...lies(p)].every((x) => x.livre_id);

/** Les livres qui partagent ce Passage. */
export const lies = (p) => (etat.ep?.passages || []).filter((x) => x.partage_avec === p.id);

/** Titre d'un Passage partagé : les livres liés puis la référence. */
export const titreBloc = (p) => [...lies(p), p].map((x) => x.titre).join(' + ');

export const estCourt = (p) => p.fin - p.debut < PASSAGE_COURT_S;

/** Fin de l'émission : la fin de sa dernière phrase, comme pour le serveur. */
export const finEmission = () => {
  const sg = etat.ep?.segments || [];
  return sg.length ? sg[sg.length - 1][1] : 0;
};

// Trous : zones qu'aucun Passage ne couvre (repérage qui a manqué un livre, Passage
// supprimé ou remis à placer) : entre deux voisins, et aussi avant le premier et après le
// dernier, pour qu'un livre s'y dépose toujours, même au début ou à la fin de l'émission.
export const trous = () => {
  const v = visibles();
  const t = [];
  // un trou long entre deux livres trahit un livre manquant ; au début et à la fin de
  // l'émission (générique, courrier), il est normal
  const ajouter = (id, debut, fin, bord = false) => {
    if (fin - debut > 0.5) t.push({ id, debut, fin, long: !bord && fin - debut > TROU_LONG_S });
  };
  ajouter('trou-debut', 0, v.length ? v[0].debut : finEmission(), true);
  v.forEach((p, k) => {
    if (k + 1 < v.length) ajouter(`trou-${p.id}`, p.fin, v[k + 1].debut);
  });
  if (v.length) ajouter('trou-fin', v[v.length - 1].fin, finEmission(), true);
  return t;
};

/**
 * Journalise les bornes qu'une correction a déplacées : celles du Passage corrigé
 * d'abord, puis celles des voisins qui ont suivi (« ↳ »).
 */
function journaliser(avant, corrigeId) {
  const apres = Object.fromEntries(etat.ep.passages.map((p) => [p.id, p]));
  const ordre = [...avant].sort((a, b) => (b.id === corrigeId) - (a.id === corrigeId));
  for (const p of ordre) {
    const q = apres[p.id];
    if (!q) continue;
    const suit = corrigeId && p.id !== corrigeId ? '↳ ' : '';
    const verbe = suit ? ' suit' : '';
    if (q.debut !== p.debut) log(`${suit}début de « ${p.titre} »${verbe} : ${fmt(p.debut)} → ${fmt(q.debut)}`);
    if (q.fin !== p.fin) log(`${suit}fin de « ${p.titre} »${verbe} : ${fmt(p.fin)} → ${fmt(q.fin)}`);
  }
}

async function corriger(action, description, corrigeId = null) {
  const ep = etat.ep;
  const avant = ep.passages.map((p) => ({ ...p }));
  const etaitValide = ep.valide;
  try {
    const data = await action();
    if (etat.ep !== ep) return null; // une autre émission a été ouverte entre-temps
    appliquer(data);
    signalerRefus(null);
    if (description) log(description);
    journaliser(avant, corrigeId);
    if (etaitValide && !ep.valide && description !== VALIDATION_RETIREE) {
      log('↳ émission repassée en 🟠 (correction après validation)');
    }
    return data;
  } catch (e) {
    if (etat.ep === ep) {
      log(`refusé : ${e.message}`);
      signalerRefus(e.message);
    }
    return null;
  }
}

const VALIDATION_RETIREE = 'validation retirée';

const trouver = (id) => etat.ep.passages.find((x) => x.id === id);

export function setDebut(id, s) {
  return corriger(() => passagesService.deplacerDebut(id, enMs(s)), null, id);
}

export function setFin(id, s) {
  return corriger(() => passagesService.deplacerFin(id, enMs(s)), null, id);
}

export function supprimer(id) {
  const p = trouver(id);
  if (!p) return null;
  return corriger(
    () => passagesService.supprimer(id),
    `« ${p.titre} » supprimé (conservé : une relance ne le recrée pas)`,
  );
}

// Un Passage partagé supprimé se restaure d'un clic, pour tous ses livres : seule sa
// référence est listée, avec les titres des livres supprimés avec elle.
export const supprimesAffiches = () => (etat.ep?.supprimes || []).filter((x) => !x.partage_avec);

export const titreSupprime = (p) => [
  ...(etat.ep?.supprimes || []).filter((x) => x.partage_avec === p.id), p,
].map((x) => x.titre).join(' + ');

export function restaurer(id) {
  const p = etat.ep.supprimes.find((x) => x.id === id);
  return corriger(() => passagesService.restaurer(id), `« ${p ? titreSupprime(p) : ''} » restauré`);
}

// Rejouer l'auto-repérage sur les Segments actuels : les Passages supprimés et les livres remis
// à placer lui sont rendus ; les Passages corrigés et figés ne bougent pas.
export async function rejouer() {
  const ep = etat.ep;
  // cliquer le bouton enregistre d'abord une borne en cours de réglage
  await enregistrementPoignee;
  if (etat.ep !== ep) return null;
  const compter = (n, quoi) => (n ? [`${n} Passage${n > 1 ? 's' : ''} ${quoi}`] : []);
  const aPlacer = ep.livresSansPassage.filter((l) => l.a_placer).length;
  const lignes = [
    ...compter(ep.supprimes.length, ep.supprimes.length > 1 ? 'supprimés' : 'supprimé'),
    ...compter(aPlacer, 'remis à placer'),
  ];
  const concerne = lignes.length
    ? `Cela concerne\n\n${lignes.join('\n')}`
    : '\n\nAucun Passage supprimé ni remis à placer.';
  const suite = ep.valide ? '\n\nLa validation de l\'émission sera retirée.' : '';
  if (!confirm(`Rejouer l'auto-repérage ? ${concerne}${suite}`)) return null;
  etat.choisi = null;
  return corriger(() => passagesService.rejouer(ep.id), 'auto-repérage rejoué');
}

// Glisser-déposer un livre sans Passage :
// - sur un trou, depuis la frise (t absent) : le livre prend tout le trou ;
// - sur un trou, depuis le texte (t = début de la phrase) : le livre commence à cette phrase,
//   ce qui précède reste un trou.
// Puis un clic sur le livre placé : tout / première partie / dernière partie (occuper()).
export async function deposer(livre, trou, t = null) {
  if (!etat.ep.livresSansPassage.includes(livre)) return null;
  const debut = t == null ? trou.debut : t;
  const data = await corriger(
    () => passagesService.deposer(
      etat.ep.id, livre.titre, enMs(debut), enMs(trou.fin),
      ...(livre.critique ? [livre.critique] : []),
    ),
    `« ${livre.titre} » déposé dans le trou ${fmt(trou.debut)}–${fmt(trou.fin)} : ${fmt(debut)}–${fmt(trou.fin)}`,
  );
  if (!data) return null;
  const p = etat.ep.passages.find((x) => x.place_main && x.titre === livre.titre && x.critique === livre.critique) || null;
  if (p) etat.choisi = p.id;
  return p;
}

// Un livre placé à la main : 'tout' = tout l'espace libre autour de lui ; 'tete' = coupé en
// deux, le livre en première partie ; 'fin' = coupé en deux, le livre en dernière partie.
export function occuper(p, mode) {
  const quoi = mode === 'tete' ? 'première partie' : mode === 'fin' ? 'dernière partie' : 'tout le trou';
  return corriger(() => passagesService.occuper(p.id, mode), `« ${p.titre} » : ${quoi}`, p.id);
}

// Retirer un Passage et remettre son livre dans « À placer » (un trou apparaît) : il se
// redépose ensuite ailleurs. C'est aussi ce qui corrige l'ordre de l'émission, qu'une
// borne ne peut pas changer.
export function remettre(p) {
  if (etat.choisi === p.id) etat.choisi = null;
  // un Passage partagé remet tous ses livres à placer
  const titre = titreBloc(p);
  return corriger(() => passagesService.remettre(p.id), `« ${titre} » remis à placer`);
}

// Figer un Passage : ses deux bornes sont confirmées, plus rien ne les déplace (ni une
// poignée, ni un 📍, ni un voisin corrigé) jusqu'à ce qu'on le défige.
export function basculerFige(p) {
  return p.fige
    ? corriger(() => passagesService.defiger(p.id), `« ${p.titre} » défigé`)
    : corriger(() => passagesService.figer(p.id), `🔒 « ${p.titre} » figé`);
}

// Passage partagé : un livre présenté d'un seul tenant avec le suivant prend son Passage
// (du début de l'un à la fin de l'autre) ; délié, il redevient « à placer ».
export function lier(p) {
  const v = visibles();
  const suivant = v[v.findIndex((x) => x.id === p.id) + 1];
  return corriger(
    () => passagesService.lier(p.id),
    `🔗 « ${p.titre} » partage le Passage de « ${suivant?.titre ?? 'suivant'} »`,
  );
}

export function delier(p) {
  return corriger(
    () => passagesService.delier(p.id),
    `« ${p.titre} » délié : le Passage est coupé en deux, les livres se le partagent`,
  );
}

/** Clic sur la chaîne entre `p` et la carte suivante : lie deux Passages, ou coupe un partagé. */
export function basculerChaine(p, suivant) {
  const j = jonction(p, suivant);
  if (!j || j.desactive) return null;
  return j.lie ? delier(p) : lier(p);
}

export function basculerValidation() {
  const id = etat.ep.id;
  return etat.ep.valide
    ? corriger(() => passagesService.retirerValidation(id), VALIDATION_RETIREE)
    : corriger(() => passagesService.valider(id), '✅ Passages validés');
}

// --- Poignées de la frise (prototype validé #442) ---
// On dégrossit une borne en glissant sa poignée, puis on l'affine phrase par phrase au
// clavier (← / →), le texte suivant la phrase visée. Entrée ou un clic ailleurs enregistre ;
// Échap remet la borne où elle était. Une poignée ne fait jamais passer un Passage
// par-dessus son voisin : l'ordre se corrige avec « Remettre à placer ».
export const poignee = reactive({
  active: null, // la poignée sélectionnée (en cours de glisser ou réglée au clavier)
  glisse: false, // le bouton de la souris est enfoncé
  t: null, // heure (s) où la borne se poserait
  seg: null, // index du Segment visé, surligné dans le texte
});

const CONTACT_S = 0.05;

/**
 * Poignées de la frise :
 * - `frontiere` entre deux Passages qui se touchent : fin de gauche et début de droite ;
 * - `fin` / `debut` sur le bord d'un trou (ou au début et à la fin de l'émission), ou contre
 *   un Passage figé : la borne de ce Passage seulement. Un Passage figé n'a aucune poignée.
 */
export function poignees(liste, duree) {
  return toutesLesPoignees(liste, duree)
    .filter((h) => !h.gauche?.fige && !h.droite?.fige);
}

function toutesLesPoignees(liste, duree) {
  const resultat = [];
  liste.forEach((p, k) => {
    const prev = liste[k - 1];
    const next = liste[k + 1];
    if (!prev) resultat.push({ id: `d-${p.id}`, type: 'debut', t: p.debut, droite: p, min: 0, max: p.fin });
    // contre un Passage figé, pas de frontière partagée : la borne du voisin libre garde sa
    // poignée, comme au bord d'un trou, et ne s'écarte que vers l'extérieur (un trou s'ouvre)
    if (next && Math.abs(next.debut - p.fin) < CONTACT_S && !p.fige && !next.fige) {
      resultat.push({ id: `f-${p.id}`, type: 'frontiere', t: p.fin, gauche: p, droite: next, min: p.debut, max: next.fin });
    } else {
      resultat.push({ id: `fin-${p.id}`, type: 'fin', t: p.fin, gauche: p, min: p.debut, max: next ? next.debut : duree });
      if (next) resultat.push({ id: `d-${next.id}`, type: 'debut', t: next.debut, droite: next, min: p.fin, max: next.fin });
    }
  });
  return resultat;
}

/**
 * Heures où la borne peut se poser : début d'une phrase, et pour une fin aussi sa fin.
 * Au bord d'un trou, la borne va jusqu'au voisin (le trou se referme), jamais au-delà :
 * un début jusqu'à la fin du précédent, une fin jusqu'au début du suivant. Une frontière
 * ne va pas jusqu'au bout d'un des deux Passages, qui serait vidé.
 */
function heuresPossibles(h) {
  const sg = etat.ep.segments;
  const heures = h.type === 'fin' ? sg.flatMap((x) => [x[0], x[1]]) : sg.map((x) => x[0]);
  const jusquAuMin = h.type === 'debut';
  const jusquAuMax = h.type === 'fin';
  return [...new Set(heures)]
    .filter((x) => (jusquAuMin ? x >= h.min - CONTACT_S : x > h.min + CONTACT_S))
    .filter((x) => (jusquAuMax ? x <= h.max + CONTACT_S : x < h.max - CONTACT_S))
    .sort((a, b) => a - b);
}

/** Le Segment qui commence (ou finit, pour une fin) à `t`. */
export function indexSegment(t) {
  const sg = etat.ep?.segments || [];
  const i = sg.findIndex((x) => Math.abs(x[0] - t) < CONTACT_S);
  return i >= 0 ? i : sg.findIndex((x) => Math.abs(x[1] - t) < CONTACT_S);
}

const trouverPassage = (id) => etat.ep.passages.find((x) => x.id === id);

function poser(h, t) {
  // les Passages sont relus par id : un rechargement de l'état en remplace les objets
  if (h.gauche) trouverPassage(h.gauche.id).fin = t;
  if (h.droite) trouverPassage(h.droite.id).debut = t;
  poignee.t = t;
  poignee.seg = indexSegment(t);
}

export function saisirPoignee(h) {
  if (poignee.active?.id !== h.id) {
    validerPoignee();
    poignee.active = { ...h, avant: { gauche: h.gauche?.fin, droite: h.droite?.debut } };
    poignee.t = h.t;
    poignee.seg = indexSegment(h.t);
  }
  poignee.glisse = true;
}

/** Pendant le glisser : la borne suit le curseur, calée sur la phrase la plus proche. */
export function suivrePoignee(tCurseur) {
  const h = poignee.active;
  if (!h || !poignee.glisse) return;
  let meilleure = null;
  for (const x of heuresPossibles(h)) {
    if (meilleure === null || Math.abs(x - tCurseur) < Math.abs(meilleure - tCurseur)) meilleure = x;
  }
  if (meilleure !== null && meilleure !== poignee.t) poser(h, meilleure);
}

/** Fin du glisser : la poignée reste sélectionnée, réglable au clavier. */
export function lacherPoignee() {
  poignee.glisse = false;
}

/** ← / → : la phrase précédente ou suivante. */
export function pasPoignee(sens) {
  const h = poignee.active;
  if (!h) return;
  const heures = heuresPossibles(h);
  const t = sens > 0
    ? heures.find((x) => x > poignee.t + CONTACT_S)
    : [...heures].reverse().find((x) => x < poignee.t - CONTACT_S);
  if (t !== undefined) poser(h, t);
}

function remettreEnPlace(h) {
  if (h.gauche) trouverPassage(h.gauche.id).fin = h.avant.gauche;
  if (h.droite) trouverPassage(h.droite.id).debut = h.avant.droite;
}

function fermerPoignee() {
  Object.assign(poignee, { active: null, glisse: false, t: null, seg: null });
}

/** Échap : la borne revient où elle était, rien n'est enregistré. */
export function annulerPoignee() {
  const h = poignee.active;
  if (!h) return;
  remettreEnPlace(h);
  fermerPoignee();
}

/**
 * Entrée ou clic ailleurs : la nouvelle borne part au serveur, comme un 📍. Une frontière
 * se règle par le début du Passage de droite (la fin de gauche suit). Refusée, elle
 * revient où elle était.
 */
// la dernière borne envoyée par une poignée, tant que le serveur n'a pas répondu
let enregistrementPoignee = null;

export async function validerPoignee() {
  const h = poignee.active;
  if (!h) return;
  const t = poignee.t;
  // l'état d'avant, pour que le journal et un refus partent de la vraie borne
  remettreEnPlace(h);
  fermerPoignee();
  if (Math.abs(t - h.t) < CONTACT_S) return;
  enregistrementPoignee = h.type === 'fin' ? setFin(h.gauche.id, t) : setDebut(h.droite.id, t);
  await enregistrementPoignee;
}

// --- Lecteur de page : un <audio> propre à la page, source fixée par la page ---
export const lecteur = reactive({ t: 0, duree: 0, enLecture: false, arret: null, passage: null });
let audioEl = null;
let ecouteurs = {};

export function debrancherAudio() {
  if (audioEl) {
    audioEl.pause();
    for (const [evenement, ecouteur] of Object.entries(ecouteurs)) {
      audioEl.removeEventListener(evenement, ecouteur);
    }
  }
  audioEl = null;
  ecouteurs = {};
  Object.assign(lecteur, { t: 0, duree: 0, enLecture: false, arret: null, passage: null });
}

export function brancherAudio(el) {
  if (audioEl === el) return;
  debrancherAudio();
  audioEl = el;
  ecouteurs = {
    timeupdate: () => {
      lecteur.t = el.currentTime;
      if (lecteur.arret != null && el.currentTime >= lecteur.arret) {
        el.pause();
        lecteur.arret = null;
      }
    },
    loadedmetadata: () => (lecteur.duree = el.duration),
    play: () => (lecteur.enLecture = true),
    pause: () => (lecteur.enLecture = false),
  };
  for (const [evenement, ecouteur] of Object.entries(ecouteurs)) {
    el.addEventListener(evenement, ecouteur);
  }
}

export function jouer(de, jusqua = null) {
  if (!audioEl) return;
  audioEl.currentTime = Math.max(0, de);
  lecteur.arret = jusqua;
  lecteur.passage = null;
  audioEl.play();
}

/** Le Passage joué par son bouton ▶ est en cours de lecture (le bouton devient ⏸). */
export const passageEnLecture = (p) => lecteur.enLecture && lecteur.passage === p.id;

/**
 * Bouton ▶/⏸ d'un Passage : en lecture, il met en pause ; en pause dans ce Passage, il
 * reprend jusqu'à sa fin ; sinon il joue tout le Passage.
 */
export function basculerPassage(p) {
  if (!audioEl) return;
  if (passageEnLecture(p)) {
    audioEl.pause();
    return;
  }
  const reprise = lecteur.passage === p.id && lecteur.t > p.debut && lecteur.t < p.fin;
  jouer(reprise ? lecteur.t : p.debut, p.fin);
  lecteur.passage = p.id;
}

export function basculerLecture() {
  if (!audioEl) return;
  if (audioEl.paused) { lecteur.arret = null; audioEl.play(); } else audioEl.pause();
}

export function avancer(d) { if (audioEl) audioEl.currentTime = Math.max(0, audioEl.currentTime + d); }
